import unittest
from unittest.mock import patch

from contextlib import ExitStack

from demo import invoke_and_reply
from fixture import docker, fixture
from examples.postgres.provider import Postgres, Unavailable
from gateway import Gateway, IMAGE
from examples.delegation.review import Commissioner, Finding, PROGRAM, discover
from workers import DockerWorker


class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.lab = stack.enter_context(fixture())

    def setUp(self):
        self.now = 0
        self.gateway = Gateway(self.lab.reader, lambda: self.now)
        self.addCleanup(self.gateway.host.close)
        self.a = self.gateway.host.start("a")
        self.b = self.gateway.host.start("b")

    def read(self, worker, handle, resource="alpha"):
        args = worker.exchange({"resource": resource})
        return worker.exchange(self.gateway.invoke(worker.channel, handle, args))

    def test_isolation(self):
        ip = docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                    self.lab.db)
        self.assertTrue(ip)
        self.assertTrue(self.a.exchange({"probe": ip}))
        self.assertEqual(self.read(self.a, self.gateway.approve("a", "control")), {"region": "east"})

    def test_identity(self):
        handle = self.gateway.approve("a", "identity")
        before = self.lab.lookups()
        with self.assertRaises(PermissionError):
            self.read(self.b, handle)
        with self.assertRaises(PermissionError):
            self.gateway.invoke(None, handle, {"resource": "alpha"})
        with self.assertRaises(PermissionError):
            self.gateway.invoke(self.b.channel, handle, {"resource": "alpha", "worker": "a"})
        self.gateway.host.retire("a")
        peer = self.gateway.host.start("replacement")
        with self.assertRaises(PermissionError):
            self.read(peer, handle)
        self.assertEqual(self.lab.lookups(), before)
        self.assertEqual(self.read(peer, self.gateway.approve("replacement", "fresh")), {"region": "east"})

    def test_live_access(self):
        primary = self.gateway.approve("a", "primary")
        sibling = self.gateway.approve("a", "sibling")
        peer = self.gateway.approve("b", "peer")
        before = self.lab.lookups()
        self.assertEqual(self.read(self.a, primary), {"region": "east"})
        self.assertEqual(self.gateway.provider.requests[-1],
                         self.gateway.authority.events[-1]["request_id"])
        self.assertEqual(self.lab.lookups(), before + 1)
        with self.assertRaises(PermissionError):
            self.read(self.a, primary, "beta")
        self.gateway.authority.close("owner", primary, "cancelled")
        self.assertEqual(self.gateway.approve("a", "primary"), primary)
        with self.assertRaises(PermissionError):
            self.read(self.a, primary)
        self.assertEqual(self.lab.lookups(), before + 1)
        self.assertEqual(self.read(self.b, peer), {"region": "east"})
        self.assertEqual(self.lab.lookups(), before + 2)
        self.assertEqual(self.read(self.a, sibling), {"region": "east"})
        self.assertEqual(self.lab.lookups(), before + 3)
        beta = self.gateway.approve("a", "new", "beta")
        self.assertEqual(self.read(self.a, beta, "beta"), {"region": "west"})
        self.assertEqual(self.lab.lookups(), before + 4)

    def test_expiry(self):
        handle = self.gateway.approve("a", "timed")
        before = self.lab.lookups()
        self.now += 300
        with self.assertRaises(PermissionError):
            self.read(self.a, handle)
        self.assertEqual(self.lab.lookups(), before)

    def test_cancel_before_release(self):
        handle = self.gateway.approve("a", "race")
        before = self.lab.lookups()

        def cancel_after_lookup(resource, request_id):
            result = self.gateway.provider(resource, request_id)
            self.gateway.authority.close("owner", handle, "cancelled")
            return result

        with patch.object(self.gateway.tool, "provider", cancel_after_lookup):
            with self.assertRaises(PermissionError):
                self.read(self.a, handle)
        self.assertEqual(self.lab.lookups(), before + 1)
        self.assertEqual(self.gateway.authority.events[-1]["phase"], "release")

    def test_dead_worker_does_not_mask_denial(self):
        handle = self.gateway.approve("a", "exit")
        before = self.lab.lookups()

        def exit_after_lookup(resource, request_id):
            result = self.gateway.provider(resource, request_id)
            docker("kill", self.a.instance_id)
            self.a.process.wait(timeout=5)
            return result

        arguments = self.a.exchange({"resource": "alpha"})
        with patch.object(self.gateway.tool, "provider", exit_after_lookup):
            with self.assertRaisesRegex(PermissionError, "Access denied"):
                invoke_and_reply(self.gateway, self.a, handle, arguments)
        self.assertEqual(self.lab.lookups(), before + 1)
        self.assertEqual(self.gateway.authority.events[-1]["reason"], "wrong_recipient")

    def test_fresh_approval_keeps_cancelled_handle_denied(self):
        before = self.lab.lookups()
        with self.assertRaises(PermissionError):
            self.read(self.a, "unassigned")
        self.assertEqual(self.lab.lookups(), before)

        original = self.gateway.approve("a", "original")
        self.assertEqual(self.read(self.a, original), {"region": "east"})
        self.assertEqual(self.lab.lookups(), before + 1)
        self.gateway.authority.close("owner", original, "cancelled")
        with self.assertRaises(PermissionError):
            self.read(self.a, original)
        self.assertEqual(self.lab.lookups(), before + 1)

        fresh = self.gateway.approve("a", "fresh")
        self.assertEqual(self.read(self.a, fresh), {"region": "east"})
        self.assertEqual(self.lab.lookups(), before + 2)
        # A new approval for the same worker and resource must leave the old handle closed.
        with self.assertRaises(PermissionError):
            self.read(self.a, original)
        self.assertEqual(self.lab.lookups(), before + 2)

    def test_missing_and_unavailable(self):
        # Stopping a separate fixture cannot disturb another test's counter.
        with fixture() as lab:
            gateway = Gateway(lab.reader)
            self.addCleanup(gateway.host.close)
            worker = gateway.host.start("a")
            handle = gateway.approve("a", "outage")

            def lookup():
                return gateway.invoke(worker.channel, handle, worker.exchange({"resource": "alpha"}))

            self.assertEqual(lookup(), {"region": "east"})
            lab.admin("DELETE FROM records WHERE resource = 'alpha'")
            with self.assertRaisesRegex(Unavailable, "^Lookup unavailable$"):
                lookup()
            docker("stop", lab.db)
            with self.assertRaisesRegex(Unavailable, "^Lookup unavailable$"):
                lookup()


class DelegationTests(unittest.TestCase):
    def test_dynamic_specialists(self):
        launches = []

        def launch(alias):
            launches.append(alias)
            return DockerWorker(IMAGE, ("python", "-I", "-S", "-u", "-c", PROGRAM.read_text()))

        with fixture() as lab:
            host = Commissioner()
            reader = Postgres(lab.reader)
            alpha, beta = discover([{"resource": "alpha"}, {"resource": "beta"}])
            self.assertIsNone(host.decide("owner", "denied", beta, allow=False))
            self.assertEqual((launches, lab.lookups()), ([], 0))

            def approve(key):
                return host.decide("owner", key, alpha, allow=True)

            first, peer = approve("first"), approve("peer")
            with first.start("owner", reader, launch) as a, peer.start("owner", reader, launch) as b:
                self.assertEqual(len(set(launches)), 2)
                self.assertNotEqual(a.worker.instance_id, b.worker.instance_id)
                for run in (a, b):
                    self.assertEqual(docker("inspect", "-f", "{{.HostConfig.NetworkMode}}",
                                            run.worker.instance_id), "none")
                self.assertEqual(a._read(), {"region": "east"})
                self.assertEqual(lab.lookups(), 1)
                lab.admin("UPDATE records SET region='north' WHERE resource='alpha'")
                first.cancel("owner")
                with self.assertRaises(PermissionError):
                    a.deliver("reviewer")
                self.assertIsNone(a.worker.process.poll())
                self.assertEqual(lab.lookups(), 1)
                self.assertEqual(b.deliver("reviewer"), Finding(False))
                self.assertEqual(lab.lookups(), 2)

            race = approve("race")

            def cancel_after_read(resource, request_id):
                result = reader(resource, request_id)
                race.cancel("owner")
                return result

            with race.start("owner", cancel_after_read, launch) as run:
                with self.assertRaises(PermissionError):
                    run.deliver("reviewer")
                self.assertEqual(lab.lookups(), 3)
                self.assertEqual(race.authority.events[-1]["phase"], "release")

            with approve("fresh").start("owner", reader, launch) as fresh:
                self.assertEqual(fresh.deliver("reviewer"), Finding(False))
                with self.assertRaises(PermissionError):
                    fresh.tool.invoke(fresh.worker.channel, dict(
                        handle=first._handle, action="metadata.read", resource="alpha"))
                self.assertEqual(lab.lookups(), 4)
            self.assertEqual(len(launches), 4)


if __name__ == "__main__":
    for cases in (DatabaseTests, DelegationTests):
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(cases)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.testsRun or result.skipped or not result.wasSuccessful():
            raise SystemExit(1)
