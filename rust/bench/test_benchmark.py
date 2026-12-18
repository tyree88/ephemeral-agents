"""Deterministic controls for the measurement and report. No timing assertions."""
from contextlib import redirect_stdout
from fractions import Fraction
from io import StringIO
from pathlib import Path
import sys
import unittest

from report import assess, collect, tables, validate
from workload import EXPIRE, PENDING, SAMPLES, WARMUP, percentiles, schedule, track_engine

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from authorization import Authority, MetadataTool
from protected import verify
from scenario import Scenario


class BenchmarkTests(unittest.TestCase):
    def test_published_tables_match_every_trial(self):
        output = StringIO()
        with Path(__file__).with_name("m4-v1.jsonl").open() as lines, redirect_stdout(output):
            tables(collect(lines))
        report = (ROOT / "docs/rust-m4-results.md").read_text()
        for table in output.getvalue().strip().split("\n\n"):
            self.assertIn(table, report)

    def test_order_and_nearest_rank(self):
        for total in (WARMUP, SAMPLES):
            for lanes in (1, 10, 100):
                rows = schedule(lanes, total)
                sequence = [k for batch in zip(*rows, strict=True) for k in batch]
                for i, k in enumerate(sequence):
                    slot = (i * 37 + i // 100) % 100
                    self.assertEqual(k, ([0] * 60 + [1] * 15 + [2] * 10 + [3] * 10 + [4] * 5)[slot])
        self.assertEqual(percentiles(range(1, 101)), [50, 95, 99])

    def test_phase_counts_reject_a_missing_release(self):
        auth = Authority(set(), lambda: 1)
        check = track_engine(auth, "python")
        auth._evaluate(None, "worker", "metadata.read", "alpha", "invoke", 1)
        with self.assertRaisesRegex(RuntimeError, "engine call count"):
            check(1, 1)

    def test_exact_expiry_requires_the_frozen_clock_and_deadline(self):
        # Each case actually expires. Equal outcomes alone cannot prove equal work.
        for issued, duration, now in [(0, 1, 1), (0, 1, 2), (0, 2, 2), (1, 1, 2)]:
            with self.subTest(issued=issued, duration=duration, now=now):
                lab = Scenario(now=issued)
                auth = Authority({(lab.owner, "worker", "alpha")}, lab.clock)
                handle = auth.approve(lab.owner, worker="worker", recipient="worker",
                                      resource="alpha", action="metadata.read",
                                      duration=duration, request_key="expiry")
                lab.now = now
                message = dict(handle=handle, action="metadata.read", resource="alpha")
                with self.assertRaises(PermissionError):
                    MetadataTool(auth, lambda _: "worker", lab.metadata).invoke(object(), message)
                self.assertEqual(auth.events[-1]["reason"], "expired")
                observations = [([[("worker", EXPIRE, message)]], [(1, None, None)])]
                if (issued, duration, now) == (0, 1, 1):
                    verify(auth, lab, observations)
                    auth._assignments[handle].deadline = 2
                    with self.assertRaisesRegex(RuntimeError, "deadline"):
                        verify(auth, lab, observations)
                else:
                    with self.assertRaisesRegex(RuntimeError, "time|deadline"):
                        verify(auth, lab, observations)

    def test_actual_receipt_provider_and_audit_are_independent(self):
        lab = Scenario()
        auth = Authority({(lab.owner, "worker", "alpha")}, lab.clock)
        handle = auth.approve(lab.owner, worker="worker", recipient="worker",
                              resource="alpha", action="metadata.read", duration=300,
                              request_key="sample")
        message = dict(handle=handle, action="metadata.read", resource="alpha")

        def cancel(resource, request_id):
            result = lab.metadata(resource, request_id)
            auth.close(lab.owner, handle, "cancelled")
            return result

        lab.now = 1
        with self.assertRaises(PermissionError):
            MetadataTool(auth, lambda _: "worker", cancel).invoke(object(), message)
        work = [[("worker", PENDING, message)]]
        observations = [(work, [(1, None, 1)])]
        verify(auth, lab, observations)
        with self.assertRaisesRegex(RuntimeError, "reply mismatch"):
            verify(auth, lab, [(work, [(1, {"region": "east"}, 1)])])
        lab.calls.append(lab.calls[0])
        with self.assertRaisesRegex(RuntimeError, "unequal work"):
            verify(auth, lab, observations)
        lab.calls.pop()
        for event in auth.events:
            event["time"] += 1
            with self.assertRaisesRegex(RuntimeError, "time"):
                verify(auth, lab, observations)
            event["time"] -= 1
        auth.events[-1]["requested_resource"] = None
        with self.assertRaisesRegex(RuntimeError, "decision mismatch"):
            verify(auth, lab, observations)

    def test_report_refuses_missing_or_unequal_work(self):
        with self.assertRaises(ValueError):
            collect([])
        row = dict(lanes=1, pair=1, mode="protected", engine="rust", attempts=10000,
                   errors=0, elapsed_ns=10**9, peak_bytes=1, per_second=10000,
                   all_ns=[1, 2, 3], success_ns=[1, 2, 3], cancel_ns=[1, 2, 3],
                   reads=6500, delivered=6000, early=3500, withheld=500, native_calls=16500)
        job = (1, 1, "protected", "rust")
        validate(row, job)
        for change in (dict(errors=1), dict(native_calls=0), dict(reads=6499),
                       dict(delivered=6001), dict(withheld=499), dict(pair=2)):
            with self.assertRaises(RuntimeError):
                validate(row | change, job)

    def test_inclusive_limits_and_mixed_results(self):
        for limit, minimum in [(Fraction("1.10"), False), (Fraction("0.90"), True)]:
            bad = limit + Fraction(-1 if minimum else 1, 100000)
            for misses, status in enumerate(["pass", "pass", "inconclusive",
                                             "inconclusive", "miss", "miss"]):
                values = [bad] * misses + [limit] * (5 - misses)
                self.assertEqual(assess(values, limit, minimum),
                                 (status, list(range(1, misses + 1))))
