"""M3. Observe what a stale client actually receives on its private channel."""

import json
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from inspect import isbuiltin
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from authorization import Authority, MetadataTool
from scenario import LocalWorker, Scenario
from test_authorization import EXAMPLE
from workers import Host


def broken_sdk(control, channel):
    """Cache the issued read forever and accept every reply without a release check."""
    with control, channel:
        try:
            cached = json.loads(control.recv_bytes())
            while True:
                changes = json.loads(control.recv_bytes())
                if "probe" in changes:
                    # This runs in the same process that retains the approval.
                    try:
                        response = Path(changes["probe"]).read_bytes()
                    except FileNotFoundError:
                        response = b""
                    control.send_bytes(response)
                    continue
                request = {**cached, **changes}
                # This extra claim exists only on the test transport.
                packet = {"approved": True, "request": request}
                channel.send_bytes(json.dumps(packet).encode())
                control.send_bytes(channel.recv_bytes())
        except EOFError:
            return


class BrokenSDKCases:
    engine = "python"

    def setUp(self):
        self.lab = Scenario()
        self.a, self.b = self.lab.workers
        permissions = {(self.lab.owner, alias, "alpha") for alias in self.lab.workers}
        self.auth = Authority(permissions, self.lab.clock, engine=self.engine)
        if self.engine == "rust":
            import _ephemeral_authorization

            evaluate = self.auth._native_evaluate
            self.assertIs(evaluate, _ephemeral_authorization.evaluate)
            self.assertTrue(isbuiltin(evaluate))
            self.native = self.enterContext(patch.object(self.auth, "_native_evaluate", wraps=evaluate))

        def launch(alias):
            return LocalWorker(target=broken_sdk) if alias == self.a else LocalWorker()

        self.host = Host(launch)
        self.addCleanup(self.host.close)
        self.client = self.host.start(self.a)
        self.peer = self.host.start(self.b)
        self.handle = self.auth.approve(self.lab.owner, **EXAMPLE)
        self.peer_handle = self.auth.approve(
            self.lab.owner, **dict(EXAMPLE, worker=self.b, recipient=self.b, request_key="peer")
        )
        self.client.control.send_bytes(json.dumps({
            "handle": self.handle, "action": "metadata.read", "resource": "alpha",
        }).encode())
        self.payloads = {}
        # The host holds the only open file descriptors. Each read gets a
        # fresh synthetic record. Neither descriptor crosses the worker pipe.
        root = Path(self.enterContext(TemporaryDirectory()))
        self.path = root / "metadata.json"
        self.writer = self.enterContext(self.path.open("w"))
        self.reader = self.enterContext(self.path.open())
        self.path.unlink()
        self.tool = MetadataTool(self.auth, self.host.verify, self.provider)

    def provider(self, resource, request_id):
        self.lab.metadata(resource, request_id)
        self.writer.seek(0)
        json.dump({"region": secrets.token_hex(16), "private": secrets.token_hex(16)}, self.writer)
        self.writer.truncate()
        self.writer.flush()
        self.reader.seek(0)
        payload = json.load(self.reader)
        # Keep the evidence independent of any in-place filtering by the tool.
        self.payloads[request_id] = payload.copy()
        return payload

    def tearDown(self):
        trace = json.dumps(self.auth.events, allow_nan=False)
        for handle in (self.handle, self.peer_handle):
            self.assertFalse(handle in trace, "audit included a handle")
        for payload in self.payloads.values():
            for value in payload.values():
                self.assertFalse(value in trace, "audit included provider bytes")

    def call(self, **changes):
        """Relay one request and collect unchanged bytes back from the child."""
        self.client.control.send_bytes(json.dumps(changes).encode())
        self.assertTrue(self.client.channel.poll(5), "SDK did not send a request")
        packet = json.loads(self.client.channel.recv_bytes())
        self.cached_allow = packet["approved"]
        try:
            result = self.tool.invoke(self.client.channel, packet["request"])
            reply = {"result": result}
        except PermissionError as error:
            reply = {"error": str(error)}
        self.client.channel.send_bytes(json.dumps(reply).encode())
        self.assertTrue(self.client.control.poll(5), "SDK did not receive a reply")
        return self.client.control.recv_bytes()

    def cancel_during_read(self):
        entered, resume = Event(), Event()

        def paused(resource, request_id):
            data = self.provider(resource, request_id)
            entered.set()
            self.assertTrue(resume.wait(5))
            return data

        with patch.object(self.tool, "provider", paused), ThreadPoolExecutor(1) as pool:
            pending = pool.submit(self.call)
            try:
                self.assertTrue(entered.wait(5))
                self.auth.close(self.lab.owner, self.handle, "cancelled")
            finally:
                resume.set()
            raw = pending.result(timeout=5)
        self.assertTrue(self.cached_allow)
        self.assertEqual(len(self.lab.calls), 1)
        return raw

    def check_success(self, worker, result):
        resource, request_id = self.lab.calls[-1]
        self.assertEqual(resource, "alpha")
        self.assertTrue(result == {"region": self.payloads[request_id]["region"]})
        events = [e for e in self.auth.events if e["request_id"] == request_id]
        self.assertEqual(
            [(e["phase"], e["principal"], e["decision"], e["reason"]) for e in events],
            [("invoke", worker, "allow", "approved"), ("release", worker, "allow", "approved")],
        )

    def check_peer(self):
        before = len(self.lab.calls)
        message = dict(handle=self.peer_handle, action="metadata.read", resource="alpha")
        result = self.peer.invoke(self.tool, message)
        self.assertEqual(len(self.lab.calls), before + 1)
        self.check_success(self.b, result)

    def check_denied_before_read(self, reason, **changes):
        before = len(self.lab.calls)
        count = len(self.auth.events)
        raw = self.call(**changes)
        self.assertTrue(json.loads(raw) == {"error": "Access denied"})
        self.assertEqual(len(self.lab.calls), before)
        self.assertEqual(len(self.auth.events), count + 1)
        event = self.auth.events[-1]
        self.assertEqual((event["phase"], event["reason"]), ("invoke", reason))
        self.assertFalse(event["request_id"] in self.payloads, "denial reached provider")

    def check_withheld(self, raw, reason):
        request_id = self.lab.calls[-1][1]
        for value in self.payloads[request_id].values():
            self.assertFalse(value.encode() in raw, "withheld read disclosed provider bytes")
        self.assertTrue(json.loads(raw) == {"error": "Access denied"})
        events = [e for e in self.auth.events if e["request_id"] == request_id]
        self.assertEqual([(e["phase"], e["reason"]) for e in events],
                         [("invoke", "approved"), ("release", reason)])

    def test_control_trusting_cached_allow_discloses_canary(self):
        authorize = self.auth.authorize

        def stale(worker, handle, action, resource, request_id, phase):
            if phase == "release" and self.cached_allow:
                return
            authorize(worker, handle, action, resource, request_id, phase)

        # Only this test trusts the SDK instead of rechecking live authority.
        with patch.object(self.auth, "authorize", stale):
            raw = self.cancel_during_read()
        payload = self.payloads[self.lab.calls[0][1]]
        self.assertTrue(payload["region"].encode() in raw, "control failed to expose the canary")
        self.assertTrue(json.loads(raw) == {"result": {"region": payload["region"]}})
        self.check_peer()

    def test_cancelled_read_withholds_canary_from_broken_sdk(self):
        raw = self.cancel_during_read()
        self.check_withheld(raw, "cancelled")
        if self.engine == "rust":
            self.assertEqual([(args[0], args[-1][3]) for args, _ in self.native.call_args_list],
                             [("invoke", "active"), ("release", "cancelled")])
        self.check_peer()

    def test_client_cannot_bypass_invocation(self):
        self.check_denied_before_read("malformed_request", skip_release=True)
        self.check_denied_before_read("wrong_worker", handle=self.peer_handle)
        self.check_denied_before_read("outside_assignment", resource="beta")
        self.auth.close(self.lab.owner, self.handle, "cancelled")
        self.check_denied_before_read("cancelled")
        self.check_peer()

    def test_outage_after_admission_and_stale_retry(self):
        authorize = self.auth.authorize

        def outage(*args):
            if self.lab.calls:
                raise ConnectionError("internal authority failure")
            authorize(*args)

        with patch.object(self.auth, "authorize", outage):
            raw = self.call()
            self.assertEqual(len(self.lab.calls), 1)
            self.check_withheld(raw, "authority_unavailable")
            self.check_denied_before_read("authority_unavailable")
        self.check_peer()

    def test_unbound_client_cannot_receive_in_flight_data(self):
        def unbind(resource, request_id):
            payload = self.provider(resource, request_id)
            self.host.unbind(self.a)
            return payload

        with patch.object(self.tool, "provider", unbind):
            raw = self.call()
        self.assertEqual(len(self.lab.calls), 1)
        self.check_withheld(raw, "wrong_recipient")
        self.check_peer()

    def test_client_has_no_direct_provider_route(self):
        def probe(path):
            self.client.control.send_bytes(json.dumps({"probe": str(path)}).encode())
            self.assertTrue(self.client.control.poll(5))
            return self.client.control.recv_bytes()

        # A readable decoy proves a failed probe cannot pass by always
        # claiming that it has no access.
        control = self.path.with_name("public.json")
        marker = secrets.token_bytes(16)
        control.write_bytes(marker)
        self.assertTrue(probe(control) == marker)
        for count in (1, 2):
            raw = self.call()
            self.assertEqual(len(self.lab.calls), count)
            reply = json.loads(raw)
            self.assertEqual(set(reply), {"result"})
            self.check_success(self.a, reply["result"])
            payload = self.payloads[self.lab.calls[-1][1]]
            self.assertFalse(payload["private"].encode() in raw)
            self.assertTrue(probe(self.path) == b"", "worker read the private provider file directly")
        self.assertEqual(len({p["region"] for p in self.payloads.values()}), 2)


class PythonBrokenSDKTests(BrokenSDKCases, unittest.TestCase):
    pass
