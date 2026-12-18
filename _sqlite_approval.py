"""Private single-host fixture. Trusted local POSIX directory, one host generation."""

import hashlib
import os
from pathlib import Path

from _sqlite_history import replay
import json
import math
import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace

from authorization import Assignment, Authority, Request


_SCHEMA = """
CREATE TABLE IF NOT EXISTS disputes (
    id INTEGER PRIMARY KEY,
    generation TEXT NOT NULL,
    evidence TEXT NOT NULL,
    resolved_by TEXT,
    resolved_at REAL
);
CREATE TABLE IF NOT EXISTS disputed_keys (
    owner TEXT NOT NULL,
    key_hash TEXT NOT NULL,
    PRIMARY KEY(owner, key_hash)
);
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

    def __init__(self, path, permissions, clock, *, reviewers=(), reconcilers=(), **options):
        def checked_clock():
            now = clock()
            if type(now) not in (float, int) or not math.isfinite(now):
                raise _InvalidTime("Invalid authority time")
            return now

        super().__init__(permissions, checked_clock, **options)
        import fcntl

        self.path = Path(path).resolve()
        self.generation = secrets.token_hex(16)
        self._pid = os.getpid()
        self._reviewers = frozenset(reviewers)
        self._reconcilers = frozenset(reconcilers)
        self._fenced = False
        self._lease = Path(str(self.path) + ".host.lock").open("ab")
        try:
            fcntl.flock(self._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with closing(self._connect()) as db, db:
                db.executescript(_SCHEMA)
                db.execute("BEGIN IMMEDIATE")
                self._fenced = not self._consistent(db)
        except BaseException:
            self._lease.close()
            raise

    def shutdown(self):
        with self._lock:
            self._fenced = True
            self._handles.clear()
            self._assignments.clear()
            self._lease.close()

    def _live(self):
        return not self._lease.closed and self._pid == os.getpid()

    def _consistent(self, db):
        if db.execute("SELECT 1 FROM disputes WHERE resolved_by IS NULL").fetchone():
            return False
        try:
            replay(db)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            self._fenced = True
            # Preserve both accounts before an operator repairs the working tables.
            evidence = {t: [dict(r) for r in db.execute(f"SELECT * FROM {t}")]
                        for t in ("assignments", "retries", "events", "sqlite_sequence")}
            saved = db.execute("INSERT INTO disputes(generation, evidence) VALUES (?, ?)",
                               (self.generation, repr(evidence)))
            if saved.rowcount != 1:
                raise sqlite3.IntegrityError("Missing dispute")
            # Keep retry tombstones even if repair discards a disputed row.
            keys = {(r["owner"], r["key_hash"]) for r in evidence["retries"]}
            for row in evidence["events"]:
                try:
                    snapshot = json.loads(row["snapshot"])
                    owner, digest = snapshot["owner"], snapshot["key_hash"]
                    if isinstance(owner, str) and isinstance(digest, str):
                        keys.add((owner, digest))
                except (TypeError, KeyError, ValueError, RecursionError):
                    continue
            db.executemany("INSERT INTO disputed_keys VALUES (?, ?) ON CONFLICT DO NOTHING", keys)
            return False
        return True

    def _begin(self, db):
        db.execute("BEGIN IMMEDIATE")
        if not self._consistent(db):
            self._fenced = True
            db.commit()  # Only the dispute was written. Keep it across denial.
            raise PermissionError("Access denied")

    def history(self, actor):
        """Trusted host supplies authenticated actors. No approval confers inspection."""
        with self._lock:
            if not self._live() or actor not in self._reviewers:
                raise PermissionError("History denied")
            with closing(self._connect()) as db:
                return [dict(r) for r in db.execute(
                    "SELECT id, generation, evidence, resolved_by, resolved_at FROM disputes ORDER BY id")]

    def reconcile(self, actor, dispute):
        """Attest an independently repaired store. Never unfreeze this generation."""
        with self._lock:
            if not self._live() or actor not in self._reconcilers or not self._fenced:
                raise PermissionError("Reconciliation denied")
            with closing(self._connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                replay(db)
                changed = db.execute("""UPDATE disputes SET resolved_by=?, resolved_at=?
                                        WHERE id=? AND resolved_by IS NULL""",
                                     (actor, self.clock(), dispute))
                if changed.rowcount != 1:
                    raise PermissionError("Reconciliation denied")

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
            if not self._live() or self._fenced:
                raise PermissionError("Approval denied")
            with db:
                self._begin(db)
                now = self.clock()
                if db.execute("SELECT 1 FROM disputed_keys WHERE owner=? AND key_hash=?",
                              (owner, digest)).fetchone():
                    raise PermissionError("Approval denied")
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
            if not self._live() or self._fenced or not bound or bound.owner != owner:
                raise PermissionError("Closure denied")
            try:
                with closing(self._connect()) as db, db:
                    self._begin(db)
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
            if not self._live() or self._fenced:
                raise PermissionError("Access denied")
            assignment = None
            try:
                with closing(self._connect()) as db, db:
                    self._begin(db)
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
