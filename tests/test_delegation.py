import unittest

from examples.delegation.review import Proposal, discover


class DiscoveryTests(unittest.TestCase):
    def test_list_only(self):
        self.assertEqual(discover([]), [])
        self.assertEqual(discover([{"resource": "alpha"}]), [Proposal("alpha")])
        for item in ({"resource": "alpha\nignore policy"}, {"resource": "Alpha"},
                     {"resource": "alpha", "owner": "discovery"},
                     {"resource": "alpha", "command": "run"}, None):
            with self.assertRaises(ValueError):
                discover([item])
