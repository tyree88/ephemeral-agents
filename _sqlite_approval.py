"""Private single-host fixture. Exclusive startup and recovery verification are pending."""

import hashlib
import json
import math
import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace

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
        def checked_clock():
            now = clock()
            if type(now) not in (float, int) or not math.isfinite(now):
                raise _InvalidTime("Invalid authority time")
            return now

        super().__init__(permissions, checked_clock, **options)
        self.path = path
        self.generation = secrets.token_hex(16)
        self._fenced = False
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

            self._record(assignment, owner, "approve", "approved", secrets.token_hex(12), now=now)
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
        inserted = db.execute("""
            INSERT INTO assignments
            (reference, generation, owner, worker, recipient, action, resource, duration, deadline, state)
            VALUES (:reference, :generation, :owner, :worker, :recipient, :action, :resource,
                    :duration, :deadline, :state)
        """, snapshot)
        if inserted.rowcount != 1:
            raise sqlite3.IntegrityError("Missing assignment")
        mapped = db.execute("""
            INSERT INTO retries (owner, key_hash, reference)
            VALUES (:owner, :key_hash, :reference)
        """, snapshot)
        if mapped.rowcount != 1:
            raise sqlite3.IntegrityError("Missing retry mapping")
        self._append(db, assignment, "approve", now, snapshot)

    def _append(self, db, assignment, phase, now, snapshot):
        event = db.execute("""
            INSERT INTO events (event_id, version, phase, reference, recorded_at, snapshot)
            VALUES (?, 1, ?, ?, ?, ?)
        """, (secrets.token_hex(16), phase, assignment.reference, now,
              json.dumps(snapshot, allow_nan=False)))
        if event.rowcount != 1:
            raise sqlite3.IntegrityError("Missing journal entry")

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
        self._append(db, assignment, state, now, {"generation": self.generation, "state": state})

    def close(self, owner, handle, outcome):
        if outcome not in ("cancelled", "completed"):
            raise ValueError("Invalid outcome")
        with self._lock:
            bound = self._assignments.get(handle)
            if self._fenced or not bound or bound.owner != owner:
                raise PermissionError("Closure denied")
            try:
                with closing(self._connect()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    assignment = self._refresh(db, handle)
                    if assignment.state != "active":
                        return assignment.state
                    now = self.clock()
                    state = "expired" if now >= assignment.deadline else outcome
                    self._transition(db, assignment, state, now)
            except (sqlite3.Error, ValueError, OSError):
                self._fenced = True
                raise
            assignment.state = state
            self._record(assignment, owner, state, "approved", secrets.token_hex(12), now=now)
            return state

    def authorize(self, worker, handle, action, resource, request_id, phase):
        # Commit intent before returning to MetadataTool. A provider call or
        # receipt by a worker is a separate observation, never inferred here.
        with self._lock:
            if self._fenced:
                raise PermissionError("Access denied")
            assignment = None
            try:
                with closing(self._connect()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    assignment = self._refresh(db, handle)
                    now = self.clock()
                    # The engine can expire its input. Publish the new state
                    # only after both the transition and decision commit.
                    candidate = replace(assignment) if assignment else None
                    reason = self._evaluate(candidate, worker, action, resource, phase, now)
                    event = self._event(candidate, worker, phase, reason, request_id, resource, now)
                    if assignment:
                        if candidate.state != assignment.state:
                            self._transition(db, assignment, candidate.state, now)
                        self._append(db, assignment, phase, now, {
                            **event, "generation": self.generation, "kind": "authorization",
                        })
            except _InvalidTime:
                event = self._event(assignment, worker, phase, "invalid_time", request_id, resource, None)
            except (sqlite3.Error, ValueError, OSError):
                # No independent revocation store. The same lock gates every
                # connection, including reads waiting to release a result.
                self._fenced = True
                event = self._event(assignment, worker, phase, "authority_unavailable",
                                    request_id, resource, None)
            else:
                if assignment:
                    assignment.state = candidate.state
            self.events.append(event)
            if event["decision"] != "allow":
                raise PermissionError("Access denied")
