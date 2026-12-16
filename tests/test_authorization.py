import json
import unittest
from pathlib import Path

from authorization import Authority, MetadataTool, Request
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
        self.channels = {1: self.a, 2: self.b}
        self.tool = MetadataTool(self.auth, self.channels.get, self.lab.metadata)

    def test_approval_requires_owner_scope(self):
        for owner, change in [
            ("unknown", {}),
            ("backup", {"resource": "beta"}),
            (self.owner, {"recipient": self.b}),
            (self.owner, {"worker": "other", "recipient": "other"}),
        ]:
            with self.subTest(owner=owner, change=change), self.assertRaises(PermissionError):
                self.auth.approve(owner, **{**EXAMPLE, **change})

    def test_owner_scoped_retries(self):
        first = self.auth.approve(self.owner, **EXAMPLE)
        self.assertEqual(first, self.auth.approve(self.owner, **EXAMPLE))
        self.assertNotEqual(first, self.auth.approve("backup", **EXAMPLE))
        beta = dict(EXAMPLE, resource="beta")
        with self.assertRaises(ValueError):
            self.auth.approve(self.owner, **beta)
        other = self.auth.approve(self.owner, **dict(beta, request_key="second"))
        self.assertNotEqual(first, other)

    def approval(self, **changes):
        return self.auth.approve(self.owner, **{**EXAMPLE, **changes})

    def read(self, handle, channel=1, **changes):
        message = dict(handle=handle, action="metadata.read", resource="alpha")
        message.update(changes)
        return self.tool.invoke(channel, message)

    def denied(self, *args, **kwargs):
        before = len(self.lab.calls)
        with self.assertRaises(PermissionError):
            self.read(*args, **kwargs)
        self.assertEqual(len(self.lab.calls), before)

    def test_scope_and_filter(self):
        handle = self.approval()
        self.assertEqual(self.read(handle), {"region": "east"})
        self.assertEqual(len(self.lab.calls), 1)
        for target in ("beta", "alpha/../beta", "*", ["alpha"]):
            self.denied(handle, resource=target)
        self.denied(handle, action="write")
        self.denied("unknown")
        beta = self.approval(resource="beta", request_key="other")
        self.assertEqual(self.read(beta, resource="beta"), {"region": "west"})
