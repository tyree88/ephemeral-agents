"""Atomic approval evidence for the private single-host SQLite backend."""

import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from _sqlite_approval import _SQLiteApprovals
from test_authorization import EXAMPLE


class SQLiteApprovalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "authority.db"
        self.now = 2.25
        self.permissions = {(owner, EXAMPLE["worker"], resource)
                            for owner in ("owner", "other") for resource in ("alpha", "beta")}
        self.host = self.start()
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row

    def start(self):
        authority = _SQLiteApprovals(self.path, self.permissions, lambda: self.now)
        self.addCleanup(authority.shutdown)
        return authority

    def approve(self, **changes):
        return self.host.approve("owner", **{**EXAMPLE, **changes})

    def counts(self):
        return tuple(self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                     for table in ("assignments", "retries", "events"))

    def test_two_connections_commit_one_replayable_approval(self):
        barrier = Barrier(2)
        connect = self.host._connect

        def simultaneous():
            db = connect()
            barrier.wait(timeout=5)
            return db

        with patch.object(self.host, "_connect", simultaneous), ThreadPoolExecutor(2) as pool:
            handles = list(pool.map(lambda _: self.approve(), range(2)))
        self.assertTrue(handles[0] == handles[1])
        self.assertEqual(self.counts(), (1, 1, 1))
        row = self.db.execute("SELECT * FROM assignments JOIN retries USING(owner, reference)").fetchone()
        event = self.db.execute("SELECT * FROM events").fetchone()
        self.assertEqual(json.loads(event["snapshot"]), dict(row))
        self.assertEqual((event["version"], event["revision"], event["phase"]), (1, 1, "approve"))
        self.assertEqual(event["reference"], row["reference"])
        self.assertEqual(row["generation"], self.host.generation)
        self.assertEqual(row["deadline"], self.now + EXAMPLE["duration"])
        for key in ("worker", "recipient", "action", "resource", "duration"):
            self.assertEqual(row[key], EXAMPLE[key])
        self.now += 10
        self.assertTrue(self.approve() == handles[0])
        for change in ({"resource": "beta"}, {"duration": 1}):
            with self.assertRaises(ValueError):
                self.approve(**change)
        self.assertEqual(self.counts(), (1, 1, 1))
        other = self.host.approve("other", **EXAMPLE)
        self.assertNotEqual(other, handles[0])
        self.assertEqual(self.counts(), (2, 2, 2))
        events = self.db.execute("SELECT revision, event_id FROM events ORDER BY revision").fetchall()
        self.assertEqual([e["revision"] for e in events], [1, 2])
        self.assertEqual(len({e["event_id"] for e in events}), 2)
        dump = "\n".join(self.db.iterdump())
        for secret in (*handles, other, EXAMPLE["request_key"]):
            self.assertFalse(secret in dump)

    def test_failed_writes_do_not_issue_a_handle_or_consume_the_key(self):
        for table in ("retries", "events"):
            with self.subTest(table=table):
                self.db.execute(f"""CREATE TRIGGER fail BEFORE INSERT ON {table}
                                  BEGIN SELECT RAISE(ABORT, 'injected'); END""")
                with patch("secrets.token_urlsafe") as mint:
                    with self.assertRaisesRegex(sqlite3.IntegrityError, "injected"):
                        self.approve()
                    mint.assert_not_called()
                self.assertEqual(self.counts(), (0, 0, 0))
                self.db.execute("DROP TRIGGER fail")
        self.assertTrue(self.approve() == self.approve())
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_deferred_constraint_failure_at_commit_never_mints(self):
        # All three INSERTs finish. Only COMMIT checks the dangling reference.
        self.db.executescript("""
            CREATE TABLE deferred_check (
                ref TEXT REFERENCES assignments(reference) DEFERRABLE INITIALLY DEFERRED
            );
            CREATE TRIGGER on_event AFTER INSERT ON events
            BEGIN INSERT INTO deferred_check VALUES ('missing'); END;
        """)
        with patch("secrets.token_urlsafe") as mint:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
                self.approve()
            mint.assert_not_called()
        self.assertEqual(self.counts(), (0, 0, 0))
        self.db.execute("DROP TRIGGER on_event")
        self.assertTrue(self.approve() == self.approve())
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_restart_cannot_rebind_prior_receipt(self):
        old = self.approve()
        prior = self.host.generation
        self.now = 0
        self.host.shutdown()
        self.host = self.start()
        self.assertNotEqual(prior, self.host.generation)
        with self.assertRaises(PermissionError):
            self.approve()
        self.assertEqual(self.counts(), (1, 1, 1))
        self.assertTrue(self.approve(request_key="fresh") != old)
        self.assertEqual(self.counts(), (2, 2, 2))

    def test_approval_requires_valid_time_and_scope(self):
        with self.assertRaises(PermissionError):
            self.approve(recipient="worker-b")
        with self.assertRaises(PermissionError):
            self.host.approve("stranger", **EXAMPLE)
        for self.now in (float("nan"), float("inf"), -float("inf"), 1e300, True, None):
            with self.assertRaises(ValueError):
                self.approve()
        self.assertEqual(self.counts(), (0, 0, 0))

    def test_disputed_record_blocks_new_work_on_startup(self):
        for statement in (
            "UPDATE assignments SET resource='beta'",
            "UPDATE assignments SET state='cancelled'",
            "DELETE FROM retries",
            "UPDATE retries SET owner='other'",
            "UPDATE events SET version=2",
            "UPDATE events SET revision=0",
            "UPDATE events SET snapshot='[]'",
            "DELETE FROM events",
        ):
            with self.subTest(statement=statement), tempfile.TemporaryDirectory() as root:
                path = Path(root) / "history.db"
                host = _SQLiteApprovals(path, self.permissions, lambda: 0)
                host.approve("owner", **EXAMPLE)
                host.shutdown()
                db = sqlite3.connect(path)
                with db:
                    db.execute(statement)
                db.close()
                host = _SQLiteApprovals(path, self.permissions, lambda: 0)
                try:
                    with self.assertRaises(PermissionError):
                        host.approve("owner", **{**EXAMPLE, "request_key": "fresh"})
                finally:
                    host.shutdown()
