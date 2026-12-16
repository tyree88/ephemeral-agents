from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import unittest

from examples.delegation.review import Commissioner, Proposal, discover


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
        self.host = Commissioner(lambda: self.now)
        self.review = self.approve("a")

    def approve(self, key, resource="alpha"):
        return self.host.decide("owner", key, Proposal(resource), allow=True)

    def test_one_launch(self):
        def attempt(_):
            try:
                with self.review.start("owner") as worker:
                    return worker.instance_id
            except PermissionError:
                return None

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(attempt, range(8))), 1)
        self.assertIsNone(attempt(0))
        self.assertIs(self.approve("a"), self.review)

    def test_no_unauthorized_start(self):
        for actor in ("discovery", "specialist"):
            with self.assertRaises(PermissionError), self.review.start(actor, self.fail):
                self.fail()
        self.review.cancel("owner")
        with self.assertRaises(PermissionError), self.review.start("owner", self.fail):
            self.fail()
        other = self.approve("b")
        self.now = 60
        with self.assertRaises(PermissionError), other.start("owner", self.fail):
            self.fail()

    def test_partial_start(self):
        from examples.delegation.review import Specialist

        for mode in ("cancel", "expire", "failed"):
            review = self.approve(mode)
            worker = Specialist(review.alias)
            self.addCleanup(worker.close)

            def launch(alias):
                if mode == "cancel":
                    review.cancel("owner")
                elif mode == "expire":
                    self.now += 60
                else:
                    worker.exchange = lambda _: "failed"
                return worker

            with self.assertRaises(PermissionError), review.start("owner", launch):
                self.fail()
            self.assertIsNotNone(worker.process.poll())
