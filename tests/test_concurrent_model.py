"""A dead peer must wake the other worker and leave no data or process behind."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import Mock, patch

from examples.delegation import live, reasoning, review


class ConcurrentTests(unittest.TestCase):
    def test_exit_before_barrier(self):
        host = review.Commissioner()
        approved = [host.decide("owner", key, review.Proposal("alpha"), allow=True)
                    for key in ("a", "b")]
        lab = Mock()
        lab.lookups.return_value = 0
        barrier = Barrier(2, timeout=5)
        waiting = Event()
        processes = []

        class Local(review.Specialist):
            def __init__(self, session):
                super().__init__("local")
                self.session = session
                processes.append(self.process)

            def exchange(self, value, *, limit):
                if self.session.port == 2 and value == "ready":
                    if not waiting.wait(3):
                        raise AssertionError("First worker did not reach dispatch")
                    self.process.kill()
                    self.process.wait(timeout=2)
                    raise BrokenPipeError("Peer exited")
                return self.session.relay(super().exchange, value, limit)

        def dispatch(port, payload, notify):
            waiting.set()
            notify()
            self.fail("A lone worker passed the barrier")

        self.enterContext(patch.object(review, "PROGRAM", reasoning.PROGRAM))
        self.enterContext(patch.object(live, "ModelWorker", Local))
        self.enterContext(patch.object(reasoning, "completion", dispatch))
        report = self.enterContext(patch("builtins.print"))
        trace = live.context(4, 1, 1, 1)
        with ThreadPoolExecutor(2) as pool:
            a, b = [pool.submit(live.evaluate, lab, task, True, index + 1, task=str(index),
                                trace=trace, synchronize=barrier)
                    for index, task in enumerate(approved)]
            self.assertIsInstance(b.exception(timeout=4), BrokenPipeError)
            self.assertIsInstance(a.exception(timeout=2), reasoning.ModelError)
        self.assertEqual(len(processes), 2)
        self.assertTrue(all(p.poll() is not None for p in processes))
        self.assertEqual(report.call_count, 2)
        for call in report.call_args_list:
            self.assertIn('"reads": 0', call.args[0])
            self.assertIn('"finding": null', call.args[0])
        for task in approved:
            self.assertEqual(task.cancel("owner"), "cancelled")
