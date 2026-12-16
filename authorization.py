"""Task-scoped metadata access. Only the trusted host calls this module."""

import re
import secrets
from threading import Lock
from dataclasses import dataclass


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
    deadline: float
    state: str = "active"

    def status(self, now):
        if self.state == "active" and now >= self.deadline:
            self.state = "expired"
        return self.state


class Authority:
    def __init__(self, permissions, clock):
        self.permissions = frozenset(permissions)
        self.clock = clock
        self._lock = Lock()
        self._assignments = {}
        self._requests = {}

    def _check_owner(self, owner, request):
        # This read-only tool returns its finding directly to the calling worker.
        if (owner, request.worker, request.resource) not in self.permissions:
            raise PermissionError("Approval denied")
        if request.recipient != request.worker:
            raise PermissionError("Approval denied")

    def approve(self, owner, **fields):
        request = Request(**fields)
        self._check_owner(owner, request)
        key = (owner, request.request_key)
        with self._lock:
            if key in self._requests:
                handle = self._requests[key]
                if self._assignments[handle].request != request:
                    raise ValueError("Request key already used with different inputs")
                return handle

            handle = secrets.token_urlsafe()
            self._assignments[handle] = Assignment(owner, request, self.clock() + request.duration)
            self._requests[key] = handle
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
            return assignment.state

    def authorize(self, worker, handle, action, resource):
        with self._lock:
            assignment = self._assignments.get(handle)
            if assignment and assignment.status(self.clock()) == "active":
                request = assignment.request
                if (worker, action, resource) == (request.worker, request.action, request.resource):
                    return
            raise PermissionError("Access denied")


class MetadataTool:
    def __init__(self, authority, verify, provider):
        self.authority = authority
        self.verify = verify
        self.provider = provider

    def invoke(self, channel, message):
        if not isinstance(message, dict) or set(message) != {"handle", "action", "resource"} or not all(
            type(value) is str for value in message.values()
        ):
            raise PermissionError("Access denied")
        try:
            worker = self.verify(channel)
            self.authority.authorize(worker, **message)
        except OSError:
            # An unavailable verifier or authority cannot grant access.
            raise PermissionError("Access denied") from None
        metadata = self.provider(message["resource"], secrets.token_hex(12))
        return {"region": metadata["region"]}
