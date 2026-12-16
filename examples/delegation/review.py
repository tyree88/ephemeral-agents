"""Local commissioning example. Only the trusted host calls this module."""

import secrets
import time
from dataclasses import dataclass
from threading import Lock

from authorization import Authority


@dataclass(frozen=True)
class Proposal:
    resource: str
    requester: str = "discovery"
    recipient: str = "reviewer"
    action: str = "metadata.read"
    specialist: str = "region-check"


def discover(inventory):
    """The list-only agent sees aliases. The host supplies every other field."""
    proposals = []
    for item in inventory:
        if (type(item) is not dict or set(item) != {"resource"}
                or item["resource"] not in ("alpha", "beta")):
            raise ValueError("Unknown inventory entry")
        proposals.append(Proposal(item["resource"]))
    return proposals


class Commissioner:
    """Fixture principals come from trusted callers, never from agent messages."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._lock = Lock()
        self._decisions = {}

    def decide(self, actor, key, proposal, *, allow, seconds=60):
        if actor != "owner":
            raise PermissionError("Owner required")
        if (type(proposal) is not Proposal or proposal.resource not in ("alpha", "beta")
                or proposal != Proposal(proposal.resource) or type(allow) is not bool
                or type(seconds) is not int or not 1 <= seconds <= 300):
            raise ValueError("Invalid review scope")
        scope = (proposal, allow, seconds)
        with self._lock:
            if key not in self._decisions:
                review = Review(key, proposal, seconds, self.clock) if allow else None
                self._decisions[key] = scope, review
            original, review = self._decisions[key]
            if scope != original:
                raise ValueError("Conflicting owner request")
            return review


class Review:
    """Host-only state for a single owner decision."""

    def __init__(self, key, proposal, seconds, clock):
        self.resource = proposal.resource
        self.recipient = proposal.recipient
        self.alias = secrets.token_hex(12)
        # Start the clock at approval. The reserved alias has no channel yet.
        self.authority = Authority({("owner", self.alias, self.resource)}, clock)
        self._handle = self.authority.approve(
            "owner", worker=self.alias, recipient=self.alias, resource=self.resource,
            action=proposal.action, duration=seconds, request_key=key,
        )
