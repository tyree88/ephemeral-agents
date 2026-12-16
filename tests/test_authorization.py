import json
import unittest
from pathlib import Path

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
        from authorization import Request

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
