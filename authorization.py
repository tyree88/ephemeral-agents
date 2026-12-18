"""Task-scoped metadata access. Only the trusted host calls this module."""

import re
import secrets
from dataclasses import dataclass
from math import isfinite
from threading import Lock


@dataclass(frozen=True)
class Request:
    worker: str
    action: str
    resource: str
    recipient: str
    duration: int
    request_key: str

    def __post_init__(self):
        # Reject ambiguous names instead of rewriting them before the provider call.
        for value in (self.worker, self.resource, self.recipient, self.request_key):
            if type(value) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value):
                raise ValueError("Invalid identifier")
        if self.action != "metadata.read":
            raise ValueError("Unsupported operation")
        if type(self.duration) is not int or not 1 <= self.duration <= 300:
            raise ValueError("Expected 1 to 300 seconds")


@dataclass
class Assignment:
    owner: str
    request: Request
    reference: str
    deadline: float
    state: str = "active"

    def status(self, now):
        if self.state == "active" and now >= self.deadline:
            self.state = "expired"
        return self.state


class Authority:
    """The host authenticates owners. Workers can only call the protected tool."""

    def __init__(self, permissions, clock, *, engine="python"):
        if engine == "rust":
            from _ephemeral_authorization import evaluate

            if not callable(evaluate):
                raise RuntimeError("Invalid Rust authorization binding")
            self._native_evaluate = evaluate
        elif engine != "python":
            raise ValueError("Unknown authorization engine")
        self._engine = engine
        self.permissions = frozenset(permissions)
        self.resources = {resource for _, _, resource in self.permissions}
        self.clock = clock
        self._lock = Lock()
        # Retry history contains no bearer handles. Both live indexes belong
        # to this host generation only. Worker aliases are never recycled.
        self._requests = {}      # (owner, request key) -> assignment
        self._handles = {}       # public reference -> live handle
        self._assignments = {}   # live handle -> assignment
        self.events = []

    def _record(self, assignment, actor, phase, reason, request_id, target=None, *, now=None):
        if now is None:
            try:
                now = self.clock()
            except (ValueError, OSError):
                # An early denial still needs an event if the clock rejects
                # its sample. Never use a missing timestamp to grant access.
                if reason == "approved":
                    raise
        self.events.append(self._event(assignment, actor, phase, reason, request_id, target, now))

    def _event(self, assignment, actor, phase, reason, request_id, target, now):
        # Only copy approved aliases. Raw messages and handles can contain secrets.
        request = assignment.request if assignment else None
        return {
            "time": now if now is not None and isfinite(now) else None,
            "request_id": request_id,
            "assignment": assignment.reference if assignment else None,
            "principal": actor,
            "worker": request.worker if request else None,
            "operation": request.action if request else None,
            "approved_resource": request.resource if request else None,
            "requested_resource": target if target in self.resources else None,
            "phase": phase,
            "decision": "allow" if reason == "approved" else "deny",
            "reason": reason,
        }

    def record_denial(self, phase, reason, request_id, actor=None, target=None):
        self._record(None, actor, phase, reason, request_id, target)

    def approve(self, owner, **fields):
        request = Request(**fields)
        # This read-only tool returns its finding directly to the calling worker.
        scope = (owner, request.worker, request.resource)
        if scope not in self.permissions or request.recipient != request.worker:
            raise PermissionError("Approval denied")
        key = (owner, request.request_key)
        with self._lock:
            if key in self._requests:
                assignment = self._requests[key]
                if assignment.request != request:
                    raise ValueError("Request key already used with different inputs")
                # A historical receipt can never mint a replacement binding.
                handle = self._handles.get(assignment.reference)
                if handle is None or self._assignments.get(handle) is not assignment:
                    raise PermissionError("Approval denied")
                return handle

            handle = secrets.token_urlsafe()
            assignment = Assignment(
                owner, request, secrets.token_hex(12), self.clock() + request.duration
            )
            self._assignments[handle] = assignment
            self._record(assignment, owner, "approve", "approved", secrets.token_hex(12))
            self._handles[assignment.reference] = handle
            self._requests[key] = assignment
            return handle

    def close(self, owner, handle, outcome):
        if outcome not in ("cancelled", "completed"):
            raise ValueError("Invalid outcome")
        with self._lock:
            assignment = self._assignments.get(handle)
            if not assignment or assignment.owner != owner:
                raise PermissionError("Closure denied")
            if assignment.status(self.clock()) == "active":
                assignment.state = outcome
                self._record(assignment, owner, outcome, "approved", secrets.token_hex(12))
            return assignment.state

    def _rust_reason(self, phase, worker, action, resource, assignment, now):
        facts = None
        if assignment:
            request = assignment.request
            facts = (request.worker, request.recipient, request.resource,
                     assignment.state, assignment.deadline)
        try:
            result = self._native_evaluate(phase, worker, action, resource, now, facts)
        except Exception:
            # Never retry through another engine or copy native errors into the trace.
            return "authority_unavailable"
        if type(result) is not tuple or len(result) != 2:
            return "authority_unavailable"
        reason, expire = result
        if type(reason) is not str or type(expire) is not bool:
            return "authority_unavailable"
        if not expire and reason in {
            "unknown_assignment", "wrong_recipient", "wrong_worker",
            "outside_assignment", "invalid_time", "invalid_assignment",
        }:
            return reason
        if not expire and reason in {"cancelled", "completed", "expired"}:
            # Only the host can confirm that authority has already ended.
            return reason if assignment and assignment.state == reason else "authority_unavailable"

        # Only these two results can enable a read or change live state.
        # Reject contradictory facts without retrying the decision in Python.
        if result not in (("approved", False), ("expired", True)):
            return "authority_unavailable"
        if not assignment or assignment.state != "active" or phase not in ("invoke", "release"):
            return "authority_unavailable"
        if worker != request.worker or request.recipient != worker:
            return "authority_unavailable"
        if not (isfinite(now) and isfinite(assignment.deadline)):
            return "authority_unavailable"
        if expire != (now >= assignment.deadline):
            return "authority_unavailable"
        if expire:
            assignment.state = "expired"
        elif action != request.action or resource != request.resource:
            return "authority_unavailable"
        return reason

    def _evaluate(self, assignment, worker, action, resource, phase, now):
        """Caller serializes the decision and any lazy expiry with its journal."""
        # Specialist launch and bind still use the Python reference.
        if self._engine == "rust" and phase not in ("launch", "bind"):
            reason = self._rust_reason(phase, worker, action, resource, assignment, now)
        elif not assignment:
            reason = "unknown_assignment"
        elif phase == "release" and worker != assignment.request.recipient:
            reason = "wrong_recipient"
        elif worker != assignment.request.worker:
            reason = "wrong_worker"
        elif assignment.state == "active" and not (isfinite(now) and isfinite(assignment.deadline)):
            reason = "invalid_time"
        elif assignment.status(now) != "active":
            reason = assignment.state
        elif action != assignment.request.action or resource != assignment.request.resource:
            reason = "outside_assignment"
        else:
            reason = "approved"

        return reason

    def authorize(self, worker, handle, action, resource, request_id, phase):
        with self._lock:
            assignment = self._assignments.get(handle)
            now = self.clock()
            reason = self._evaluate(assignment, worker, action, resource, phase, now)
            self._record(assignment, worker, phase, reason, request_id, resource, now=now)
            if reason != "approved":
                raise PermissionError("Access denied")


class MetadataTool:
    def __init__(self, authority, verify, provider, *, field="region"):
        # The host fixes the one releasable field when wiring the provider.
        if field not in ("region", "status"):
            raise ValueError("Unsupported metadata field")
        self.field = field
        self.authority = authority
        self.verify = verify
        self.provider = provider

    def invoke(self, channel, message):
        request_id = secrets.token_hex(12)
        if (
            not isinstance(message, dict)
            or set(message) != {"handle", "action", "resource"}
            or not all(type(value) is str for value in message.values())
            # JSON may decode an unpaired surrogate that cannot cross the UTF-8 boundary.
            or any(re.search(r"[\ud800-\udfff]", value) for value in message.values())
        ):
            self.authority.record_denial("invoke", "malformed_request", request_id)
            raise PermissionError("Access denied")

        handle, action, resource = message["handle"], message["action"], message["resource"]

        def check(phase):
            try:
                worker = self.verify(channel)
            except OSError:
                self.authority.record_denial(phase, "verifier_unavailable", request_id)
                raise PermissionError("Access denied") from None
            try:
                self.authority.authorize(worker, handle, action, resource, request_id, phase)
            except (ConnectionError, TimeoutError):
                self.authority.record_denial(
                    phase, "authority_unavailable", request_id, worker, resource
                )
                raise PermissionError("Access denied") from None

        check("invoke")
        # Never hold the authority lock across I/O. Cancellation may win before release.
        metadata = self.provider(resource, request_id)
        check("release")
        return {self.field: metadata[self.field]}
