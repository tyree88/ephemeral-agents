"""Task-scoped metadata access. Only the trusted host calls this module."""

import re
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


class Authority:
    def __init__(self, permissions, clock):
        self.permissions = frozenset(permissions)
        self.clock = clock

    def check_owner(self, owner, request):
        # This read-only tool returns its finding directly to the calling worker.
        if (owner, request.worker, request.resource) not in self.permissions:
            raise PermissionError("Approval denied")
        if request.recipient != request.worker:
            raise PermissionError("Approval denied")
