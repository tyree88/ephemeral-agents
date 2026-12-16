import json
import unittest
from pathlib import Path

from authorization import Authority, Request
from scenario import Scenario


EXAMPLE = json.loads(Path(__file__).with_name("approval.example.json").read_text())


class ProviderTests(unittest.TestCase):
    def test_provider_itself_allows_both_buckets(self):
        lab = Scenario()
        for bucket in ("alpha", "beta"):
            self.assertIn("private", lab.metadata(bucket, "sample"))
        self.assertEqual(len(lab.calls), 2)


class RequestTests(unittest.TestCase):
    def test_bounded_request(self):

        Request(**EXAMPLE)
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
                    Request(**{**EXAMPLE, key: value})


class AuthorizationTests(unittest.TestCase):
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
        self.auth = Authority(self.permissions, self.lab.clock)

    def test_approval_requires_owner_scope(self):
        for owner, change in [
            ("unknown", {}),
            ("backup", {"resource": "beta"}),
            (self.owner, {"recipient": self.b}),
            (self.owner, {"worker": "other", "recipient": "other"}),
        ]:
            with self.subTest(owner=owner, change=change), self.assertRaises(PermissionError):
                self.auth.check_owner(owner, Request(**{**EXAMPLE, **change}))
