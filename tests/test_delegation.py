from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from tempfile import NamedTemporaryFile
from threading import Event
from unittest.mock import Mock, patch
import unittest

from examples.delegation.review import Commissioner, Finding, Proposal, Specialist, discover
from scenario import Scenario


class DiscoveryTests(unittest.TestCase):
    def test_list_only(self):
        self.assertEqual(discover([]), [])
        self.assertEqual(discover([{"resource": "alpha"}]), [Proposal("alpha")])
        for item in ({"resource": "alpha\nignore policy"}, {"resource": "Alpha"},
                     {"resource": "alpha", "owner": "discovery"},
                     {"resource": "alpha", "command": "run"}, None):
            with self.assertRaises(ValueError):
                discover([item])


class ApprovalTests(unittest.TestCase):
    def test_independent_owner(self):
        host = Commissioner()
        proposal = Proposal("alpha")
        for actor in ("discovery", "specialist", None):
            with self.assertRaises(PermissionError):
                host.decide(actor, "one", proposal, allow=True)
        self.assertIsNone(host.decide("owner", "one", proposal, allow=False))
        with self.assertRaises(ValueError):
            host.decide("owner", "one", proposal, allow=True)
        for changes in (dict(action="write"), dict(recipient="peer"), dict(resource="other"),
                        dict(requester="worker"), dict(specialist="shell")):
            with self.assertRaises(ValueError):
                host.decide("owner", "other", replace(proposal, **changes), allow=True)

    def test_duplicate_decisions(self):
        host = Commissioner()

        def approve(resource="alpha", seconds=60):
            return host.decide("owner", "one", Proposal(resource), allow=True, seconds=seconds)

        with ThreadPoolExecutor(4) as pool:
            reviews = list(pool.map(lambda _: approve(), range(8)))
        self.assertEqual(len(set(reviews)), 1)
        with self.assertRaises(ValueError):
            approve("beta")
        with self.assertRaises(ValueError):
            approve(seconds=61)


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.lab = Scenario()
        self.host = Commissioner(lambda: self.now)
        self.review = self.approve("a")

    def approve(self, key, resource="alpha"):
        return self.host.decide("owner", key, Proposal(resource), allow=True)

    def test_one_launch(self):
        launch = Mock(side_effect=Specialist)
        entered, resume = Event(), Event()

        def attempt():
            try:
                with self.review.start("owner", self.lab.metadata, launch):
                    entered.set()
                    if launch.call_count == 1:
                        self.assertTrue(resume.wait(5))
                    return True
            except PermissionError:
                return False

        # A duplicate can start and then fail binding. Count launches before shutdown.
        with ThreadPoolExecutor(4) as pool:
            first = pool.submit(attempt)
            try:
                self.assertTrue(entered.wait(5))
                retries = [pool.submit(attempt) for _ in range(3)]
                for retry in retries:
                    retry.result(timeout=6)
            finally:
                resume.set()
            self.assertTrue(first.result())
        self.assertFalse(attempt())
        self.assertEqual(launch.call_count, 1)
        self.assertIs(self.approve("a"), self.review)

    def test_no_unauthorized_start(self):
        for actor in ("discovery", "specialist"):
            with self.assertRaises(PermissionError), self.review.start(actor, self.lab.metadata, self.fail):
                self.fail()
        self.review.cancel("owner")
        with self.assertRaises(PermissionError), self.review.start("owner", self.lab.metadata, self.fail):
            self.fail()
        other = self.approve("b")
        self.now = 60
        with self.assertRaises(PermissionError), other.start("owner", self.lab.metadata, self.fail):
            self.fail()

    def test_partial_start(self):
        for mode in ("cancel", "expire", "failed"):
            review = self.approve(mode)
            started = []

            def launch(alias):
                worker = Specialist(alias)
                started.append(worker.process)
                if mode == "cancel":
                    review.cancel("owner")
                elif mode == "expire":
                    self.now += 60
                else:
                    worker.exchange = Mock(return_value="failed")
                return worker

            with self.assertRaises(PermissionError), review.start("owner", self.lab.metadata, launch):
                self.fail()
            self.assertIsNotNone(started[0].poll())

    def test_reused_channel(self):
        with self.review.start("owner", self.lab.metadata) as a:
            self.assertEqual(a.worker.exchange("ready"), "ready")
            peer = self.approve("peer")
            with self.assertRaisesRegex(PermissionError, "Channel already bound"):
                with peer.start("owner", self.lab.metadata, lambda _: a.worker):
                    self.fail()
            self.assertFalse(self.lab.calls)
            self.assertEqual(a.deliver("reviewer"), Finding(True))

    def test_oversized_frame(self):
        # Padding disappears during JSON decoding. Reject the entire frame first.
        with NamedTemporaryFile("w") as script:
            script.write("""print(input(), flush=True)
print(input(), flush=True)
input()
print(' ' * 512 + '{"matches_east": true}', flush=True)
input()
""")
            script.flush()
            with patch("examples.delegation.review.PROGRAM", script.name):
                with self.assertRaisesRegex(PermissionError, "oversized"):
                    with self.review.start("owner", self.lab.metadata) as run:
                        run.deliver("reviewer")
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual(self.review.cancel("owner"), "cancelled")

    def test_concurrent_delivery(self):
        with self.review.start("owner", self.lab.metadata) as run, ThreadPoolExecutor(2) as pool:
            results = [pool.submit(run.deliver, "reviewer") for _ in range(2)]
            self.assertEqual(sum(r.exception() is None for r in results), 1)
            self.assertEqual(sum(isinstance(r.exception(), PermissionError) for r in results), 1)
        self.assertEqual(len(self.lab.calls), 1)

    def test_binding(self):
        peer = self.approve("b")
        with self.review.start("owner", self.lab.metadata) as a, peer.start("owner", self.lab.metadata) as b:
            self.assertNotEqual(a.worker.instance_id, b.worker.instance_id)
            msg = dict(action="metadata.read", resource="alpha", handle=self.review._handle)
            for channel, request in [
                (b.worker.channel, msg), (None, msg), (a.worker.channel, dict(msg, handle=peer._handle)),
                (a.worker.channel, dict(msg, action="write")), (a.worker.channel, dict(msg, resource="beta")),
                (a.worker.channel, dict(msg, worker=self.review.alias)),
            ]:
                with self.assertRaises(PermissionError):
                    a.tool.invoke(channel, request)
            self.assertEqual(self.lab.calls, [])
            self.assertEqual(a.deliver("reviewer"), Finding(True))
        with self.approve("replacement").start("owner", self.lab.metadata) as successor:
            with self.assertRaises(PermissionError):
                a.tool.invoke(successor.worker.channel, msg)
            self.assertEqual(len(self.lab.calls), 1)

    def test_startup_consumes_approval_time(self):
        self.now = 59
        with self.review.start("owner", self.lab.metadata) as run:
            self.now = 60
            with self.assertRaises(PermissionError):
                run.deliver("reviewer")
        self.assertEqual(self.lab.calls, [])

    def test_recipient(self):
        for actor in ("discovery", "owner", None):
            with self.assertRaises(PermissionError), self.approve(str(actor).lower()).start(
                    "owner", self.lab.metadata) as run:
                run.deliver(actor)
        self.assertFalse(self.lab.calls)
        with self.review.start("owner", self.lab.metadata) as run:
            self.assertEqual(run.deliver("reviewer"), Finding(True))
            with self.assertRaises(PermissionError):
                run.deliver("reviewer")
        self.assertEqual(len(self.lab.calls), 1)
        self.assertIsNotNone(run.worker.process.poll())
        self.assertEqual(self.review.cancel("owner"), "completed")

    def test_reject_malformed_finding(self):
        for i, bad in enumerate([True, {}, {"matches_east": 1}, {"matches_east": "x" * 1024},
                                 {"matches_east": True, "region": "east"}]):
            with self.assertRaises(PermissionError), self.approve(str(i)).start(
                    "owner", self.lab.metadata) as run:
                messages = []

                def exchange(message, *, limit):
                    messages.append(message)
                    return message if "resource" in message else bad

                run.worker.exchange = exchange
                run.deliver("reviewer")
            self.assertEqual(messages, [{"resource": "alpha"}, {"region": "east"}])
            self.assertIsNotNone(run.worker.process.poll())
            trace = str(run.review.authority.events)
            self.assertNotIn(run.review._handle, trace)
            self.assertNotIn("private", trace)

    def test_cancel_before_shutdown(self):
        with self.review.start("owner", self.lab.metadata) as run:
            with self.assertRaises(PermissionError):
                self.review.cancel("discovery")
            for _ in range(2):
                self.assertEqual(self.review.cancel("owner"), "cancelled")
            with self.assertRaises(PermissionError):
                run.deliver("reviewer")
            self.assertIsNone(run.worker.process.poll())
            self.assertFalse(self.lab.calls)

    def test_late_result(self):
        for stage in ("lookup", "finding"):
            for end in ("cancelled", "expired"):
                with self.subTest(stage=stage, end=end):
                    self.race(stage, end)

    def race(self, stage, end):
        review = self.approve(stage + end)
        before = len(self.lab.calls)
        paused, resume = Event(), Event()
        with review.start("owner", self.lab.metadata) as run, ThreadPoolExecutor(1) as pool:
            target, name = (run.tool, "provider") if stage == "lookup" else (run, "_assess")
            original = getattr(target, name)

            def hold(*args):
                value = original(*args)
                paused.set()
                self.assertTrue(resume.wait(5))
                return value

            with patch.object(target, name, hold):
                result = pool.submit(run.deliver, "reviewer")
                try:
                    self.assertTrue(paused.wait(5))
                    if end == "cancelled":
                        review.cancel("owner")
                    else:
                        self.now += 60
                finally:
                    resume.set()
                with self.assertRaises(PermissionError):
                    result.result(timeout=5)
        self.assertEqual(len(self.lab.calls), before + 1)
        self.assertEqual(review.cancel("owner"), end)

    def test_exit_and_cleanup_error(self):
        with self.assertRaisesRegex(PermissionError, "Worker exited") as failure:
            with self.review.start("owner", self.lab.metadata) as run:
                assess = run._assess

                def exit_after_finding():
                    finding = assess()
                    run.worker.close()
                    run.worker.close = Mock(side_effect=OSError)
                    return finding

                run._assess = exit_after_finding
                run.deliver("reviewer")
        self.assertIn("cleanup", failure.exception.__notes__[0])
        self.assertEqual(self.review.cancel("owner"), "cancelled")

    def test_independent_reviews(self):
        for resource in ("alpha", "beta"):
            proposals = discover([{"resource": name} for name in ("alpha", resource)])
            first, peer = [self.host.decide("owner", resource + str(i), proposal, allow=True)
                           for i, proposal in enumerate(proposals)]
            before = len(self.lab.calls)
            with first.start("owner", self.lab.metadata) as a, peer.start("owner", self.lab.metadata) as b:
                first.cancel("owner")
                for run in (a, b):
                    with patch.object(run.review.authority, "authorize", side_effect=ConnectionError):
                        with self.assertRaises(PermissionError):
                            run.deliver("reviewer")
                        self.assertEqual(run.review.authority.events[-1]["reason"], "authority_unavailable")
                with self.assertRaises(PermissionError):
                    a.deliver("reviewer")
                self.assertEqual(len(self.lab.calls), before)
                self.assertEqual(b.deliver("reviewer"), Finding(resource == "alpha"))
                self.assertEqual(len(self.lab.calls), before + 1)
                self.assertEqual([self.lab.calls[-1][1]], peer.releases())
            for run in (a, b):
                self.assertIsNotNone(run.worker.process.poll())
            with self.approve("fresh-" + resource).start("owner", self.lab.metadata) as fresh:
                self.assertEqual(fresh.deliver("reviewer"), Finding(True))
            with self.assertRaises(PermissionError), first.start("owner", self.lab.metadata):
                self.fail()
