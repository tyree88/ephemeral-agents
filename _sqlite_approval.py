"""Private single-host fixture. Durable decision audit and recovery are pending."""

import hashlib
import json
import math
import secrets
import sqlite3
from contextlib import closing, contextmanager
from threading import RLock

from authorization import Assignment, Authority, Request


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


class _InvalidTime(ValueError):
    """An invalid clock sample denies the operation without a storage fault."""


class _SQLiteApprovals(Authority):
    """One instance per host generation. Open a separate connection per operation."""

    def __init__(self, path, permissions, clock, **options):
        self._sample = None

        def checked_clock():
            with self._lock:
                if self._sample is not None:
                    return self._sample
                now = clock()
            if type(now) not in (float, int) or not math.isfinite(now):
                raise _InvalidTime("Invalid authority time")
            return now

        super().__init__(permissions, checked_clock, **options)
        self.path = path
        self.generation = secrets.token_hex(16)
        # The inherited decision engine also takes this lock.
        self._lock = RLock()
        self._fenced = False
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _at(self, now):
        # Caller holds the host lock. Reuse the transaction timestamp for
        # the inherited engine and its trace, never across provider I/O.
        self._sample = now
        try:
            yield
        finally:
            self._sample = None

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
            if self._fenced:
                raise PermissionError("Approval denied")
            with db:
                db.execute("BEGIN IMMEDIATE")
                now = self.clock()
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

            with self._at(now):
                self._record(assignment, owner, "approve", "approved", secrets.token_hex(12))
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

    def _refresh(self, db, handle):
        assignment = self._assignments.get(handle)
        if assignment is None:
            return None
        req = assignment.request
        row = db.execute("""
            SELECT state FROM assignments
            WHERE reference=? AND generation=? AND owner=? AND worker=? AND recipient=?
              AND action=? AND resource=? AND duration=? AND deadline=?
        """, (assignment.reference, self.generation, assignment.owner, req.worker,
              req.recipient, req.action, req.resource, req.duration, assignment.deadline)).fetchone()
        if not row or row["state"] not in ("active", "expired", "completed", "cancelled"):
            raise PermissionError("Access denied")
        if assignment.state != "active" and assignment.state != row["state"]:
            raise PermissionError("Access denied")
        assignment.state = row["state"]
        return assignment

    def _transition(self, db, assignment, state, now):
        changed = db.execute("""
            UPDATE assignments SET state=?
            WHERE reference=? AND generation=? AND state='active'
        """, (state, assignment.reference, self.generation))
        if changed.rowcount != 1:
            raise sqlite3.IntegrityError("Conflicting terminal state")
        event = db.execute("""
            INSERT INTO events (event_id, version, phase, reference, recorded_at, snapshot)
            VALUES (?, 1, ?, ?, ?, ?)
        """, (secrets.token_hex(16), state, assignment.reference, now,
              json.dumps({"generation": self.generation, "state": state})))

        if event.rowcount != 1:
            raise sqlite3.IntegrityError("Missing terminal event")

    def close(self, owner, handle, outcome):
        if outcome not in ("cancelled", "completed"):
            raise ValueError("Invalid outcome")
        with self._lock:
            if self._fenced:
                raise PermissionError("Closure denied")
            try:
                with closing(self._connect()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    assignment = self._refresh(db, handle)
                    if not assignment or assignment.owner != owner:
                        raise PermissionError("Closure denied")
                    if assignment.state != "active":
                        return assignment.state
                    now = self.clock()
                    state = "expired" if now >= assignment.deadline else outcome
                    self._transition(db, assignment, state, now)
            except (sqlite3.Error, ValueError):
                self._fenced = True
                raise
            assignment.state = state
            with self._at(now):
                self._record(assignment, owner, state, "approved", secrets.token_hex(12))
            return state

    def authorize(self, worker, handle, action, resource, request_id, phase):
        # Each call ends its transaction before returning to MetadataTool. In
        # particular, provider I/O never blocks a competing owner cancellation.
        with self._lock:
            if self._fenced:
                raise PermissionError("Access denied")
            try:
                with closing(self._connect()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    assignment = self._refresh(db, handle)
                    active = assignment is not None and assignment.state == "active"
                    try:
                        now = self.clock()
                        with self._at(now):
                            super().authorize(worker, handle, action, resource, request_id, phase)
                    except PermissionError:
                        # Propagating a denial inside the transaction would undo
                        # lazy expiry. Commit it before denying the caller.
                        if active and assignment.state == "expired":
                            self._transition(db, assignment, "expired", now)
                    else:
                        return
            except _InvalidTime:
                # Do not sample a failing clock again to explain the denial.
                self.events.append({
                    "time": None, "request_id": request_id, "phase": phase,
                    "assignment": assignment.reference if assignment else None,
                    "principal": worker, "decision": "deny", "reason": "invalid_time",
                    "worker": assignment.request.worker if assignment else None,
                    "operation": assignment.request.action if assignment else None,
                    "approved_resource": assignment.request.resource if assignment else None,
                    "requested_resource": resource if resource in self.resources else None,
                })
            except (sqlite3.Error, ValueError):
                self._fenced = True
                raise PermissionError("Access denied") from None
            raise PermissionError("Access denied")
