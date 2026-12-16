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
