"""Run the public authorization contract against the private SQLite fixture."""

import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier, Event
from unittest.mock import Mock

from _sqlite_approval import _SQLiteApprovals
from scenario import LocalWorker
from test_authorization import AuthorizationCases


class SQLiteAuthorizationTests(AuthorizationCases, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "authority.db"
        super().setUp()

    def launch(self, alias):
        return LocalWorker()

    def open_authority(self):
        return _SQLiteApprovals(self.path, self.permissions, self.lab.clock)

    def assert_history(self, state, phases):
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT state FROM assignments").fetchall(), [(state,)])
            rows = db.execute("""SELECT phase FROM events
                                 WHERE phase NOT IN ('invoke', 'release')
                                 ORDER BY revision""").fetchall()
            self.assertEqual([row[0] for row in rows], phases)

    def test_competing_terminal_reasons(self):
        handle = self.approval()
        barrier = Barrier(2)

        def close(reason):
            barrier.wait(timeout=5)
            return self.auth.close(self.owner, handle, reason)

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(close, ("completed", "cancelled"))
        self.assertIn(first, ("completed", "cancelled"))
        self.assertEqual(first, second)
        self.lab.now = 301
        self.denied(handle)
        self.assert_history(first, ["approve", first])

    def test_single_expiry_after_identity_check(self):
        handle = self.approval(duration=1)
        self.lab.now = 1
        self.denied(handle, caller=self.b)
        self.assert_history("active", ["approve"])
        self.denied(handle, resource="beta")
        self.denied(handle)
        self.assertEqual(self.auth.close(self.owner, handle, "completed"), "expired")
        self.assert_history("expired", ["approve", "expired"])

    def test_cancellation_during_read_withholds_result(self):
        super().test_cancellation_during_read_withholds_result()
        self.denied(self.approval())
        self.assertEqual(len(self.lab.calls), 1)
        self.assert_history("cancelled", ["approve", "cancelled"])

    def test_terminal_journal_failure_rolls_back_and_blocks_retry(self):
        handle = self.approval()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TRIGGER fail BEFORE INSERT ON events
                          BEGIN SELECT RAISE(ABORT, 'injected'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.auth.close(self.owner, handle, "cancelled")
        self.assert_history("active", ["approve"])
        self.denied(handle)
        with self.assertRaises(PermissionError):
            self.approval()

    def test_invalid_time_cannot_release_data(self):
        def invalid_clock(resource, request_id):
            self.lab.now = float("nan")
            return self.lab.metadata(resource, request_id)

        self.tool.provider = invalid_clock
        with self.assertRaises(PermissionError):
            self.read(self.approval())
        self.assertEqual(len(self.lab.calls), 1)

        event = self.auth.events[-1]
        self.assertEqual((event["time"], event["phase"], event["reason"]),
                         (None, "release", "invalid_time"))
        self.lab.now = 1
        self.tool.provider = self.lab.metadata
        self.assertEqual(self.read(self.approval()), {"region": "east"})

    def test_changed_scope_between_decisions_blocks_release(self):
        def change_scope(resource, request_id):
            result = self.lab.metadata(resource, request_id)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("UPDATE assignments SET resource='beta'")
            return result

        self.tool.provider = change_scope
        handle = self.approval()
        with self.assertRaises(PermissionError):
            self.read(handle)
        self.denied(handle)
        self.assertEqual(len(self.lab.calls), 1)

    def test_expiry_and_audit_share_one_time_sample(self):
        clock = Mock(return_value=0)
        self.auth = _SQLiteApprovals(self.path, self.permissions, clock)
        self.tool.authority = self.auth
        handle = self.approval(duration=1)
        clock.side_effect = [1, float("nan")]
        self.denied(handle)
        self.assert_history("expired", ["approve", "expired"])
        self.assertEqual(self.auth.events[-1]["time"], 1)
        self.assertEqual(clock.call_count, 2)
        clock.side_effect = None
        clock.return_value = 2
        self.denied(handle)
        self.assert_history("expired", ["approve", "expired"])

    def decisions(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [json.loads(row[0]) for row in db.execute("""
                SELECT snapshot FROM events WHERE phase IN ('invoke', 'release')
                ORDER BY revision
            """)]

    def fail_insert(self, phase, failure="ABORT, 'injected'"):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(f"""CREATE TRIGGER fail_insert BEFORE INSERT ON events
                           WHEN NEW.phase = '{phase}'
                           BEGIN SELECT RAISE({failure}); END""")

    def test_durable_intent_precedes_provider_and_distinguishes_failure(self):
        handle = self.approval()
        original = self.tool.provider

        def failed_provider(resource, request_id):
            self.assertEqual(self.decisions()[0]["request_id"], request_id)
            raise RuntimeError("provider failed")

        self.tool.provider = failed_provider
        # Invoke the tool directly so the local worker need not wait for a
        # reply when this synthetic provider raises instead of returning.
        with self.assertRaisesRegex(RuntimeError, "provider failed"):
            self.tool.invoke(self.host.worker(self.a).channel, {
                "handle": handle, "action": "metadata.read", "resource": "alpha",
            })
        self.assertEqual(self.lab.calls, [])
        self.tool.provider = original
        self.assertEqual(self.read(handle), {"region": "east"})
        self.denied(handle, resource="beta")
        events = self.decisions()
        self.assertEqual([(e["phase"], e["decision"]) for e in events],
                         [("invoke", "allow"), ("invoke", "allow"),
                          ("release", "allow"), ("invoke", "deny")])
        self.assertTrue(all(e["kind"] == "authorization" for e in events))
        self.assertEqual(events[1]["request_id"], self.lab.calls[0][1])
        self.assertEqual(events[2]["request_id"], self.lab.calls[0][1])
        self.assertEqual(events[3]["requested_resource"], "beta")
        self.assertEqual(events[3]["approved_resource"], "alpha")
        for secret in (handle, "synthetic-private-field", "east"):
            self.assertNotIn(secret, json.dumps(events))

    def test_missing_invocation_record_prevents_provider_call(self):
        handle = self.approval()
        self.fail_insert("invoke")
        self.denied(handle)
        self.assertEqual(self.decisions(), [])
        self.assertEqual(self.auth.events[-1]["reason"], "authority_unavailable")

    def test_silently_skipped_release_record_withholds_result(self):
        handle = self.approval()
        self.fail_insert("release", "IGNORE")
        with self.assertRaisesRegex(PermissionError, "^Access denied$"):
            self.read(handle)
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual([e["phase"] for e in self.decisions()], ["invoke"])
        self.assertEqual(self.auth.events[-1]["decision"], "deny")
        self.denied(handle)

    def test_failed_cancellation_fences_pending_release_and_survives_restart(self):
        handle = self.approval()
        entered, resume = Event(), Event()

        def paused(resource, request_id):
            result = self.lab.metadata(resource, request_id)
            entered.set()
            self.assertTrue(resume.wait(5))
            return result

        self.tool.provider = paused
        self.fail_insert("cancelled")
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.read, handle)
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(sqlite3.IntegrityError):
                    self.auth.close(self.owner, handle, "cancelled")
                self.assert_history("active", ["approve"])
                with closing(sqlite3.connect(self.path)) as db:
                    db.execute("DROP TRIGGER fail_insert")
            finally:
                resume.set()
            with self.assertRaises(PermissionError):
                future.result(timeout=5)
        self.denied(handle)
        self.assertEqual([e["phase"] for e in self.decisions()], ["invoke"])
        self.restart_authority()
        self.denied(handle)
        with self.assertRaises(PermissionError):
            self.approval()
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual(self.read(self.approval(request_key="fresh")), {"region": "east"})

    def test_release_commit_failure_cannot_publish_a_staged_allow(self):
        handle = self.approval()
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE deferred_check (
                    ref TEXT REFERENCES assignments(reference) DEFERRABLE INITIALLY DEFERRED
                );
                CREATE TRIGGER fail_commit AFTER INSERT ON events WHEN NEW.phase='release'
                BEGIN INSERT INTO deferred_check VALUES ('missing'); END;
            """)
        with self.assertRaisesRegex(PermissionError, "^Access denied$"):
            self.read(handle)
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual([e["phase"] for e in self.decisions()], ["invoke"])
        self.assertEqual([(e["phase"], e["decision"]) for e in self.auth.events],
                         [("approve", "allow"), ("invoke", "allow"), ("release", "deny")])
        self.denied(handle)
