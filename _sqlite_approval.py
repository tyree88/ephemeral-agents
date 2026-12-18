"""Private single-host approval storage. No read path until recovery is verified."""

import hashlib
import json
import math
import secrets
import sqlite3
from contextlib import closing
from threading import Lock

from authorization import Assignment, Request


_SCHEMA = """
CREATE TABLE IF NOT EXISTS assignments (
    reference TEXT PRIMARY KEY NOT NULL,
    generation TEXT NOT NULL,
    owner TEXT NOT NULL,
    worker TEXT NOT NULL,
    recipient TEXT NOT NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    duration INTEGER NOT NULL,
    deadline REAL NOT NULL,
    state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS retries (
    owner TEXT NOT NULL,
    key_hash TEXT NOT NULL,
    reference TEXT UNIQUE NOT NULL REFERENCES assignments(reference),
    PRIMARY KEY(owner, key_hash)
);
CREATE TABLE IF NOT EXISTS events (
    revision INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT UNIQUE NOT NULL,
    version INTEGER NOT NULL,
    phase TEXT NOT NULL,
    reference TEXT NOT NULL REFERENCES assignments(reference),
    recorded_at REAL NOT NULL,
    snapshot TEXT NOT NULL
);
"""


class _SQLiteApprovals:
    """One instance per host generation. Open a separate connection per operation."""

    def __init__(self, path, permissions, clock):
        self.path = path
        self.permissions = frozenset(permissions)
        self.clock = clock
        self.generation = secrets.token_hex(16)
        self._lock = Lock()
        self._handles = {}
        self._assignments = {}
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.path, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def approve(self, owner, **fields):
        request = Request(**fields)
        if ((owner, request.worker, request.resource) not in self.permissions
                or request.recipient != request.worker):
            raise PermissionError("Approval denied")
        digest = hashlib.sha256(request.request_key.encode("ascii")).hexdigest()
        # Serialize commit and publication of the in-memory binding. A retry
        # cannot observe the committed row before its live handle is registered.
        with closing(self._connect()) as db, self._lock:
            with db:
                db.execute("BEGIN IMMEDIATE")
                now = self.clock()
                if type(now) not in (float, int) or not math.isfinite(now):
                    raise ValueError("Invalid approval time")
                prior = db.execute(
                    "SELECT reference FROM retries WHERE owner = ? AND key_hash = ?",
                    (owner, digest),
                ).fetchone()
                if prior is not None:
                    return self._retry(owner, prior["reference"], request)
                deadline = float(now) + request.duration
                if not math.isfinite(deadline) or deadline <= now:
                    raise ValueError("Invalid deadline")
                assignment = Assignment(owner, request, secrets.token_hex(12), deadline)
                self._insert(db, assignment, digest, now)

            handle = secrets.token_urlsafe()
            self._assignments[handle] = assignment
            self._handles[assignment.reference] = handle
            return handle

    def _retry(self, owner, reference, request):
        # Never reconstruct a handle or compare a previous generation's clock.
        handle = self._handles.get(reference)
        assignment = self._assignments.get(handle)
        if not assignment or assignment.owner != owner or assignment.reference != reference:
            raise PermissionError("Approval denied")
        if assignment.request != request:
            raise ValueError("Request key already used with different inputs")
        return handle

    def _insert(self, db, assignment, digest, now):
        request = assignment.request
        snapshot = dict(
            reference=assignment.reference, generation=self.generation,
            owner=assignment.owner, worker=request.worker, recipient=request.recipient,
            action=request.action, resource=request.resource, duration=request.duration,
            deadline=assignment.deadline, state=assignment.state, key_hash=digest,
        )
        db.execute("""
            INSERT INTO assignments
            (reference, generation, owner, worker, recipient, action, resource, duration, deadline, state)
            VALUES (:reference, :generation, :owner, :worker, :recipient, :action, :resource,
                    :duration, :deadline, :state)
        """, snapshot)
        db.execute("""
            INSERT INTO retries (owner, key_hash, reference)
            VALUES (:owner, :key_hash, :reference)
        """, snapshot)
        db.execute("""
            INSERT INTO events (event_id, version, phase, reference, recorded_at, snapshot)
            VALUES (?, 1, 'approve', ?, ?, ?)
        """, (secrets.token_hex(16), assignment.reference, now, json.dumps(snapshot, allow_nan=False)))
