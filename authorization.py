"""Task-scoped metadata access. Only the trusted host calls this module."""

import re
import secrets
from dataclasses import dataclass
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

    def __init__(self, permissions, clock):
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

    def _record(self, assignment, actor, phase, reason, request_id, target=None):
        # Only copy approved aliases. Raw messages and handles can contain secrets.
        request = assignment.request if assignment else None
        self.events.append({
            "time": self.clock(),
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
        })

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

    def authorize(self, worker, handle, action, resource, request_id, phase):
        with self._lock:
            assignment = self._assignments.get(handle)
            if not assignment:
                reason = "unknown_assignment"
            elif phase == "release" and worker != assignment.request.recipient:
                reason = "wrong_recipient"
            elif worker != assignment.request.worker:
                reason = "wrong_worker"
            elif assignment.status(self.clock()) != "active":
                reason = assignment.state
            elif action != assignment.request.action or resource != assignment.request.resource:
                reason = "outside_assignment"
            else:
                reason = "approved"

            self._record(assignment, worker, phase, reason, request_id, resource)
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
