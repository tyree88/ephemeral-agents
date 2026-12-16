import time
import unittest

from authorization import Authority
from peer import Peer, WORKLOADS
from test_authorization import AuthorizationCases


class SpireTests(AuthorizationCases, unittest.TestCase):
    def launch(self, alias):
        # A replacement runs under the same Unix UID and SPIFFE ID as its predecessor.
        role = self.a if alias == "worker-c" else alias
        return Peer(WORKLOADS[role], expected=role)

    def test_renewal_preserves_scope_and_original_deadline(self):
        worker = self.host.worker(self.a)
        active = self.approval()
        cancelled = self.approval(request_key="cancel")
        self.read(cancelled)
        self.lab.now = 120
        self.auth.close(self.owner, cancelled, "cancelled")
        original = worker.channel.getpeercert()
        self.read(active)
        self.denied(cancelled)
        self.assertEqual(worker.channel.getpeercert(), original)

        # Observe actual rotation, independent of the simulated assignment clock.
        limit = time.monotonic() + 75
        while time.monotonic() < limit:
            time.sleep(2)
            worker.connect()
            renewed = worker.channel.getpeercert()
            if renewed["serialNumber"] != original["serialNumber"]:
                break
        else:
            self.fail("No new worker SVID within 75 seconds")
        self.assertNotEqual(renewed["notAfter"], original["notAfter"])
        self.lab.now = 299
        self.assertEqual(self.read(active), {"region": "east"})
        self.denied(cancelled)
        self.lab.now = 300
        self.denied(active)
        self.assertEqual(self.auth.events[-1]["reason"], "expired")

    def allow_another_execution(self):
        self.permissions.add((self.owner, "worker-c", "alpha"))
        self.auth = Authority(self.permissions, self.lab.clock)
        self.tool.authority = self.auth

    def test_concurrent_workers_with_same_spiffe_id(self):
        self.allow_another_execution()
        peer = self.host.start("worker-c")
        first = self.host.worker(self.a)
        self.assertEqual(first.channel.getpeercert()["subjectAltName"],
                         peer.channel.getpeercert()["subjectAltName"])
        self.assertNotEqual(first.instance_id, peer.instance_id)
        a = self.approval()
        c = self.approval(worker="worker-c", recipient="worker-c", request_key="parallel")
        self.denied(a, caller="worker-c")
        self.denied(c, caller=self.a)
        self.assertEqual(self.read(a), {"region": "east"})
        self.assertEqual(self.read(c, caller="worker-c"), {"region": "east"})

    def test_replacement_requires_fresh_approval(self):
        replacement = "worker-c"
        self.allow_another_execution()
        old = self.approval()
        self.read(old)
        first = self.host.worker(self.a)
        self.host.retire(self.a)
        second = self.host.start(replacement)
        self.assertEqual(first.role, second.role)
        self.assertNotEqual(first.instance_id, second.instance_id)
        self.denied(old, caller=replacement)
        self.assertEqual(self.auth.events[-1]["reason"], "wrong_worker")
        new = self.approval(worker=replacement, recipient=replacement, request_key="fresh")
        self.assertEqual(self.read(new, caller=replacement), {"region": "east"})

    def test_exit_during_read(self):
        self.assert_exit_denied(lambda worker: worker.process.kill())
