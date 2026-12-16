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
