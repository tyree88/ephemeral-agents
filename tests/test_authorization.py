import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from authorization import Authority, MetadataTool, Request
from workers import Host
from scenario import IssuanceSnapshot, LocalWorker, Scenario


EXAMPLE = json.loads(Path(__file__).with_name("approval.example.json").read_text())


class AuthorizationCases:
    """Supply a host-side launcher and run the same assertions on each runtime."""

    def test_provider_itself_allows_both_buckets(self):
        lab = Scenario()
        for bucket in ("alpha", "beta"):
            self.assertIn("private", lab.metadata(bucket, "sample"))
        self.assertEqual(len(lab.calls), 2)

    def open_authority(self):
        """Backends override this to open a host generation on the same store."""
        return Authority(self.permissions, self.lab.clock)

    def restart_authority(self):
        self.auth = self.open_authority()
        self.tool.authority = self.auth

    def setUp(self):
        self.lab = Scenario()
        self.owner = self.lab.owner
        self.a, self.b = self.lab.workers
        self.permissions = {
            (self.owner, self.a, "alpha"),
            (self.owner, self.b, "alpha"),
            (self.owner, self.a, "beta"),
            ("backup", self.a, "alpha"),
        }
        self.auth = self.open_authority()
        self.host = Host(self.launch)
        self.addCleanup(self.host.close)
        for alias in self.lab.workers:
            self.host.start(alias)
        self.tool = MetadataTool(self.auth, self.host.verify, self.lab.metadata)

    def test_bounded_request(self):
        for key, values in {
            "duration": [0, -1, 301, True, 1.5, "5"],
            "resource": ["*", "../alpha", "alpha ", "alpha/beta", None],
            "worker": ["", "*"],
            "recipient": ["*"],
            "action": ["write", "*"],
            "request_key": ["", "a" * 65],
            "command": ["unexpected"],
        }.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises((TypeError, ValueError)):
                    self.approval(**{key: value})

    def test_approval_requires_owner_scope(self):
        for owner, change in [
            ("unknown", {}),
            ("backup", {"resource": "beta"}),
            (self.owner, {"recipient": self.b}),
            (self.owner, {"worker": "other", "recipient": "other"}),
        ]:
            with self.subTest(owner=owner, change=change), self.assertRaises(PermissionError):
                self.auth.approve(owner, **{**EXAMPLE, **change})

    def test_simultaneous_retries_issue_one_handle(self):
        with ThreadPoolExecutor(4) as pool:
            handles = list(pool.map(lambda _: self.approval(), range(8)))
        self.assertEqual(len(set(handles)), 1)
        self.assertEqual(len(self.auth.events), 1)

    def test_owner_scoped_retries(self):
        first = self.auth.approve(self.owner, **EXAMPLE)
        self.assertTrue(first == self.auth.approve(self.owner, **EXAMPLE), "retry changed handle")
        self.assertTrue(first != self.auth.approve("backup", **EXAMPLE), "owners shared a handle")
        beta = dict(EXAMPLE, resource="beta")
        with self.assertRaises(ValueError):
            self.auth.approve(self.owner, **beta)
        other = self.auth.approve(self.owner, **dict(beta, request_key="second"))
        self.assertTrue(first != other, "distinct approvals shared a handle")

    def test_new_approval_changes_scope_with_inventory_fixed(self):
        first = self.approval()
        self.denied(first, resource="beta")
        second = self.approval(resource="beta", request_key="review-2")
        self.assertTrue(first != second, "distinct scopes shared a handle")
        self.denied(second, resource="alpha")
        self.assertEqual(self.read(second, resource="beta"), {"region": "west"})
        self.assertEqual(self.read(first), {"region": "east"})
        self.assertEqual([target for target, _ in self.lab.calls], ["beta", "alpha"])

    def approval(self, **changes):
        return self.auth.approve(self.owner, **{**EXAMPLE, **changes})

    def read(self, handle, caller=None, **changes):
        message = dict(handle=handle, action="metadata.read", resource="alpha")
        message.update(changes)
        return self.host.worker(self.a if caller is None else caller).invoke(self.tool, message)

    def denied(self, *args, **kwargs):
        before = len(self.lab.calls)
        with self.assertRaises(PermissionError):
            self.read(*args, **kwargs)
        self.assertEqual(len(self.lab.calls), before)

    def test_shared_read_contract(self):
        handle = self.approval(duration=10)
        self.lab.now = 5
        self.assertTrue(handle == self.approval(duration=10), "retry changed handle")
        self.assertEqual(sum(e["phase"] == "approve" for e in self.auth.events), 1)
        self.denied(handle, resource="beta")
        self.assertEqual(self.read(handle), {"region": "east"})
        request_id = self.lab.calls[0][1]
        self.assertEqual(
            [(e["phase"], e["decision"]) for e in self.auth.events
             if e["request_id"] == request_id],
            [("invoke", "allow"), ("release", "allow")],
        )
        self.assertEqual(self.auth.close(self.owner, handle, "cancelled"), "cancelled")
        self.denied(handle)
        self.assertEqual(self.auth.events[-1]["reason"], "cancelled")
        self.assertEqual(self.lab.calls, [("alpha", request_id)])

    def test_retry_deadline_and_denial_order(self):
        handle = self.approval(duration=10)
        self.lab.now = 9
        self.assertTrue(handle == self.approval(duration=10), "retry changed handle")
        self.assertEqual(self.read(handle), {"region": "east"})
        self.lab.now = 10
        self.denied(handle, caller=self.b)
        self.assertEqual(self.auth.events[-1]["reason"], "wrong_worker")
        self.denied(handle, resource="beta")
        self.assertEqual(self.auth.events[-1]["reason"], "expired")
        self.denied(handle)
        self.assertEqual(self.auth.events[-1]["reason"], "expired")
        self.assertEqual(len(self.lab.calls), 1)

    def test_only_host_selects_status_projection(self):
        def provider(resource, request_id):
            return {"status": 2, "region": "east", "private": "hidden"}

        self.tool = MetadataTool(self.auth, self.host.verify, provider, field="status")
        handle = self.approval()
        self.denied(handle, field="region")
        self.assertEqual(self.read(handle), {"status": 2})
        with self.assertRaises(ValueError):
            MetadataTool(self.auth, self.host.verify, provider, field="private")

    def test_scope_and_filter(self):
        handle = self.approval()
        self.assertEqual(self.read(handle), {"region": "east"})
        self.assertEqual(len(self.lab.calls), 1)
        self.denied(handle, resource="beta")
        event = self.auth.events[-1]
        self.assertEqual(event["approved_resource"], "alpha")
        self.assertEqual(event["requested_resource"], "beta")
        for target in ("alpha/../beta", "*", ["alpha"]):
            self.denied(handle, resource=target)
        self.denied(handle, action="write")
        self.denied("unknown")

    def test_completion_and_expiry_are_terminal(self):
        handle = self.approval()
        self.assertEqual(self.auth.close(self.owner, handle, "completed"), "completed")
        self.assertEqual(self.auth.close(self.owner, handle, "cancelled"), "completed")
        self.denied(self.approval())

        timed = self.approval(request_key="timed")
        self.lab.now = 299
        self.read(timed)
        self.assertTrue(timed == self.approval(request_key="timed"), "retry changed handle")
        self.lab.now = 300
        self.denied(timed)
        self.assertEqual(self.auth.close(self.owner, timed, "completed"), "expired")

    def test_outage_recovery_and_restart(self):
        cancelled = self.approval()
        active = self.approval(request_key="other")
        self.auth.close(self.owner, cancelled, "cancelled")
        for service, method in [(self.tool, "verify"), (self.auth, "authorize")]:
            with patch.object(service, method, side_effect=ConnectionError):
                self.denied(active)
                event = self.auth.events[-1]
                reason = "verifier_unavailable" if method == "verify" else "authority_unavailable"
                self.assertEqual(event["reason"], reason)
                self.assertEqual(event["decision"], "deny")
            self.denied(cancelled)
            self.read(active)

        self.restart_authority()
        self.denied(active)
        self.denied(cancelled)

    def test_redacted_trace(self):
        handle = self.approval(request_key="sensitive-input")
        self.read(handle)
        self.denied(handle, resource="synthetic-secret")
        self.auth.close(self.owner, handle, "cancelled")
        self.denied(handle)
        events = self.auth.events
        self.assertEqual(len({event["assignment"] for event in events}), 1)
        self.assertEqual(events[1]["request_id"], self.lab.calls[0][1])
        self.assertEqual(events[1]["principal"], self.a)
        self.assertEqual(events[-1]["reason"], "cancelled")
        for value in [handle, "synthetic-secret", "sensitive-input", "synthetic-private-field"]:
            self.assertFalse(value in json.dumps(events), "audit included a sensitive value")

    def test_channel_identity_is_independent_of_handle(self):
        self.assertNotEqual(self.host.worker(self.a).instance_id, self.host.worker(self.b).instance_id)
        first = self.approval()
        second = self.approval(worker=self.b, recipient=self.b, request_key="second")
        self.denied(first, caller=self.b)
        self.assertEqual(self.auth.events[-1]["principal"], self.b)
        self.assertEqual(self.auth.events[-1]["reason"], "wrong_worker")
        self.denied(first, caller=self.b, worker=self.a)
        self.assertEqual(self.auth.events[-1]["reason"], "malformed_request")
        with self.assertRaises(PermissionError):
            self.tool.invoke(None, dict(handle=first, action="metadata.read", resource="alpha"))
        self.assertEqual(self.auth.events[-1]["reason"], "wrong_worker")
        self.assertIsNone(self.auth.events[-1]["principal"])
        self.assertFalse(self.lab.calls)
        self.read(first)
        self.read(second, caller=self.b)

    def cancellation_sequence(self, *, frozen=False):
        snapshot = IssuanceSnapshot(self.lab.clock)
        if frozen:
            self.tool.authority = snapshot

        def issue(**changes):
            handle = self.approval(**changes)
            snapshot.remember(handle, Request(**{**EXAMPLE, **changes}))
            return handle

        primary = issue()
        sibling = issue(worker=self.b, recipient=self.b, request_key="peer")
        independent = issue(request_key="independent")
        with self.assertRaises(PermissionError):
            self.auth.close("backup", primary, "cancelled")

        deltas = []

        def attempt(handle, caller=None):
            before = len(self.lab.calls)
            try:
                result = self.read(handle, caller)
            except PermissionError:
                self.assertEqual(self.auth.events[-1]["reason"], "cancelled")
                self.assertEqual(len(self.lab.calls), before)
            else:
                self.assertEqual(result, {"region": "east"})
                self.assertEqual(len(self.lab.calls), before + 1)
            deltas.append(len(self.lab.calls) - before)

        attempt(primary)
        self.lab.now = 120
        for _ in range(2):
            self.assertEqual(self.auth.close(self.owner, primary, "cancelled"), "cancelled")
        attempt(primary)
        attempt(sibling, caller=self.b)
        attempt(independent)
        for alias in self.lab.workers:
            self.assertEqual(self.host.verify(self.host.worker(alias).channel), alias)
        return deltas

    def test_cancel_only_one_assignment(self):
        self.assertEqual(self.cancellation_sequence(), [1, 0, 1, 1])

    def test_frozen_permissions_admit_the_stale_read(self):
        self.assertEqual(self.cancellation_sequence(frozen=True), [1, 1, 1, 1])

    def test_cancellation_during_read_withholds_result(self):
        entered, resume = Event(), Event()
        handle = self.approval()

        def paused_read(resource, request_id):
            result = self.lab.metadata(resource, request_id)
            entered.set()
            self.assertTrue(resume.wait(5))
            return result

        self.tool.provider = paused_read
        with ThreadPoolExecutor(1) as executor:
            future = executor.submit(self.read, handle)
            try:
                self.assertTrue(entered.wait(5))
                self.auth.close(self.owner, handle, "cancelled")
            finally:
                resume.set()
            with self.assertRaises(PermissionError):
                future.result(timeout=5)
        self.assertEqual(len(self.lab.calls), 1)
        release = self.auth.events[-1]
        self.assertEqual(release["phase"], "release")
        self.assertEqual(release["request_id"], self.lab.calls[0][1])
        self.assertEqual(release["reason"], "cancelled")

    def test_deadline_reached_during_read(self):
        def slow_read(resource, request_id):
            self.lab.now = 300
            return self.lab.metadata(resource, request_id)

        self.tool.provider = slow_read
        with self.assertRaises(PermissionError):
            self.read(self.approval())
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual(self.auth.events[-1]["reason"], "expired")

    def test_nonfinite_clock_blocks_each_phase(self):
        handle = self.approval()
        for bad_time in (float("nan"), float("inf"), float("-inf")):
            for phase in ("invoke", "release"):
                with self.subTest(phase=phase, now=bad_time):
                    self.lab.now = bad_time if phase == "invoke" else 0
                    before = len(self.lab.calls)

                    def provider(resource, request_id):
                        self.lab.now = bad_time
                        return self.lab.metadata(resource, request_id)

                    self.tool.provider = provider
                    with self.assertRaisesRegex(PermissionError, "^Access denied$"):
                        self.read(handle)
                    self.assertEqual(len(self.lab.calls) - before, int(phase == "release"))
                    event = self.auth.events[-1]
                    self.assertEqual((event["phase"], event["reason"]), (phase, "invalid_time"))
                    self.assertIsNone(event["time"])
        json.dumps(self.auth.events, allow_nan=False)

    def assert_exit_denied(self, stop):
        worker = self.host.worker(self.a)

        def exit_before_release(resource, request_id):
            metadata = self.lab.metadata(resource, request_id)
            stop(worker)
            worker.process.wait(timeout=5)
            return metadata

        self.tool.provider = exit_before_release
        with self.assertRaises(PermissionError):
            self.read(self.approval())
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual(self.auth.events[-1]["phase"], "release")
        self.assertEqual(self.auth.events[-1]["reason"], "wrong_recipient")

    def test_recipient_is_reverified(self):
        def changed_binding(resource, request_id):
            self.host.unbind(self.a)
            return self.lab.metadata(resource, request_id)

        self.tool.provider = changed_binding
        with self.assertRaises(PermissionError):
            self.read(self.approval())
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual(self.auth.events[-1]["decision"], "deny")
        self.assertEqual(self.auth.events[-1]["reason"], "wrong_recipient")

    def test_unpaired_surrogates_are_malformed_before_authorization(self):
        handle = self.approval(duration=10)
        self.denied(handle, resource="café")
        self.assertEqual(self.auth.events[-1]["reason"], "outside_assignment")
        for now in (9, 10):
            self.lab.now = now
            for field, value in (("action", "\ud800"), ("resource", "\udfff")):
                with self.subTest(now=now, field=field):
                    self.denied(handle, **{field: value})
                    event = self.auth.events[-1]
                    self.assertEqual(event["reason"], "malformed_request")
                    self.assertIsNone(event["assignment"])
        self.denied(handle)
        self.assertEqual(self.auth.events[-1]["reason"], "expired")

    def test_malformed_request_still_records_denial_with_invalid_time(self):
        handle = self.approval()
        self.lab.now = float("nan")
        before = len(self.auth.events)
        with self.assertRaisesRegex(PermissionError, "^Access denied$"):
            self.read(handle, resource="\udfff")
        self.assertFalse(self.lab.calls)
        self.assertEqual(len(self.auth.events), before + 1)
        event = self.auth.events[-1]
        self.assertEqual((event["phase"], event["decision"], event["reason"]),
                         ("invoke", "deny", "malformed_request"))
        self.assertIsNone(event["time"])
        self.assertIsNone(event["assignment"])
        self.assertFalse(handle in json.dumps(event, allow_nan=False), "audit included a handle")


class AuthorizationTests(AuthorizationCases, unittest.TestCase):
    def launch(self, alias):
        return LocalWorker()


class EngineSelectionTests(unittest.TestCase):
    def test_only_explicit_rust_selection_requires_the_binding(self):
        with patch.dict("sys.modules", {"_ephemeral_authorization": None}):
            Authority(set(), Scenario().clock)
            with self.assertRaises(ImportError):
                Authority(set(), Scenario().clock, engine="rust")
            with self.assertRaises(ValueError):
                Authority(set(), Scenario().clock, engine="auto")


class ExistingAgentTests(unittest.TestCase):
    def test_receipt_alone_cannot_reissue_a_handle(self):
        lab = Scenario()
        permissions = {(lab.owner, EXAMPLE["worker"], EXAMPLE["resource"])}
        original = Authority(permissions, lab.clock)
        handle = original.approve(lab.owner, **EXAMPLE)
        # Simulate only the retained history, with no live indexes.
        restarted = Authority(permissions, lab.clock)
        restarted._requests = original._requests.copy()
        self.assertFalse(handle in repr(restarted._requests), "receipt included a handle")
        with self.assertRaises(PermissionError):
            restarted.approve(lab.owner, **EXAMPLE)
        self.assertFalse(restarted.events)

    def test_existing_worker_requires_approval(self):
        # The application owns this process before the tool or assignment exists.
        worker = LocalWorker()
        self.addCleanup(worker.close)
        lab = Scenario()
        alias = lab.workers[0]

        def verify(channel):
            return alias if worker.proves(channel) else None

        authority = Authority({(lab.owner, alias, "alpha")}, lab.clock)
        tool = MetadataTool(authority, verify, lab.metadata)
        request = {"action": "metadata.read", "resource": "alpha"}

        with self.assertRaises(PermissionError):
            worker.invoke(tool, dict(request, handle="unissued"))
        self.assertEqual(lab.calls, [])
        self.assertEqual(authority.events[-1]["principal"], alias)
        self.assertEqual(authority.events[-1]["reason"], "unknown_assignment")

        handle = authority.approve(lab.owner, **EXAMPLE)
        result = worker.invoke(tool, dict(request, handle=handle))
        self.assertEqual(result, {"region": "east"})
        self.assertEqual(lab.calls, [("alpha", authority.events[-1]["request_id"])])
