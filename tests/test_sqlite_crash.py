"""Process boundaries for one Python host with SQLite and Python decisions."""

import multiprocessing
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch

from _sqlite_approval import _SQLiteApprovals
from test_authorization import EXAMPLE


def start(path):
    return _SQLiteApprovals(path, {("owner", EXAMPLE["worker"], "alpha")}, lambda: 0)


def run_host(path, signal, point):
    # Only the target transaction uses this connection. Stop inside __exit__
    # so the parent can kill us before Python returns a handle or a receipt.
    def pause():
        signal.send(point)
        signal.recv()

    class Boundary(sqlite3.Connection):
        def __exit__(self, kind, value, traceback):
            if kind is None and point == "before":
                pause()
            result = super().__exit__(kind, value, traceback)
            if kind is None and point in ("after", "cancel"):
                pause()
            return result

    host = start(path)
    if point == "exclusive":
        pause()
    if point == "cancel":
        handle = host.approve("owner", **EXAMPLE)
        signal.send(handle)

    connect = sqlite3.connect
    with patch.object(sqlite3, "connect", lambda *a, **kw: connect(*a, factory=Boundary, **kw)):
        if point == "cancel":
            host.close("owner", handle, "cancelled")
        else:
            host.approve("owner", **EXAMPLE)


class SQLiteCrashTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "authority.db"

    @contextmanager
    def stopped(self, point):
        ctx = multiprocessing.get_context("spawn")
        parent, child = ctx.Pipe()
        process = ctx.Process(target=run_host, args=(self.path, child, point))
        process.start()
        child.close()
        try:
            self.assertTrue(parent.poll(10))
            handle = None
            if point == "cancel":
                handle = parent.recv()
                self.assertTrue(parent.poll(10))
            self.assertTrue(parent.recv() == point)
            yield handle
        finally:
            process.kill()
            process.join(10)
            parent.close()
            self.assertFalse(process.is_alive())
            self.assertLess(process.exitcode, 0)
            process.close()

    def reopen(self):
        host = start(self.path)
        self.addCleanup(host.shutdown)
        return host

    def check_store(self, phases, states):
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT phase FROM events ORDER BY revision").fetchall(),
                             [(p,) for p in phases])
            self.assertEqual(db.execute("SELECT state FROM assignments").fetchall(),
                             [(s,) for s in states])
            self.assertEqual(db.execute("SELECT count(*) FROM retries").fetchone()[0], len(states))

    def test_exit_before_approval_commit(self):
        with self.stopped("before"):
            pass
        self.check_store([], [])
        host = self.reopen()
        handle = host.approve("owner", **EXAMPLE)
        self.assertTrue(host.approve("owner", **EXAMPLE) == handle)
        self.check_store(["approve"], ["active"])

    def test_exit_after_commit_before_response(self):
        with self.stopped("after"):
            pass
        self.check_store(["approve"], ["active"])
        host = self.reopen()
        with self.assertRaises(PermissionError):
            host.approve("owner", **EXAMPLE)
        self.check_store(["approve"], ["active"])

    def test_committed_cancellation_survives_exit(self):
        with self.stopped("cancel") as old:
            pass
        host = self.reopen()
        with self.assertRaises(PermissionError):
            host.approve("owner", **EXAMPLE)
        with self.assertRaises(PermissionError):
            host.authorize(EXAMPLE["worker"], old, "metadata.read", "alpha", "old", "invoke")
        self.check_store(["approve", "cancelled"], ["cancelled"])

    def test_second_process_cannot_start_until_host_exits(self):
        with self.stopped("exclusive"):
            with self.assertRaises(BlockingIOError):
                start(self.path)
        self.reopen().approve("owner", **EXAMPLE)
        self.check_store(["approve"], ["active"])
