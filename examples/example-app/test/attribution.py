"""Negative controls against the real disposable database."""

import unittest

from examples.postgres.fixture import fixture
from storage import MeasuredStorage


class Attribution(unittest.TestCase):
    def test_wrong_worker_and_an_unreported_read(self):
        with fixture() as lab:
            store = MeasuredStorage(lab)
            request = "f" * 24
            store.lookup("b", "alpha", request)
            with self.assertRaisesRegex(RuntimeError, "Unattributed"):
                store.reconcile("a", request, True)
            # One real lookup is incompatible with a reported pre-admission denial.
            fresh = MeasuredStorage(lab)
            with self.assertRaisesRegex(RuntimeError, "Unattributed"):
                fresh.reconcile("b", request, False)
            self.assertEqual(fresh.reconcile("b", request, True), 1)


if __name__ == "__main__":
    unittest.main()
