"""Local commissioning example. Only the trusted host calls this module."""

import secrets
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from dataclasses import dataclass
from threading import Lock

from authorization import Authority, MetadataTool
from workers import Host, StreamWorker

PROGRAM = Path(__file__).with_name("specialist.py")


class Specialist(StreamWorker):
    def __init__(self, alias):
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-S", str(PROGRAM)], env={},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
        self.instance_id = self.process.pid
        self.channel = self.process.stdout

    def proves(self, channel):
        return channel is self.channel and self.process.poll() is None

    def close(self):
        with suppress(BrokenPipeError), self.process:
            self.process.kill()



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
        self._lock = Lock()
        self._claimed = False

    def cancel(self, actor):
        return self.authority.close(actor, self._handle, "cancelled")

    @contextmanager
    def start(self, actor, provider, launch=Specialist):
        if actor != "owner":
            raise PermissionError("Owner required")
        with self._lock:
            if self._claimed:
                raise PermissionError("Already claimed")
            self.authority.authorize(self.alias, self._handle, "metadata.read",
                                     self.resource, self.alias, "launch")
            self._claimed = True

        # Cancellation must remain possible while the worker starts or waits for I/O.
        host = Host(launch)
        try:
            worker = host.start(self.alias)
            if worker.exchange("ready") != "ready":
                raise PermissionError("Unexpected worker")
            self.authority.authorize(host.verify(worker.channel), self._handle, "metadata.read",
                                     self.resource, self.alias, "bind")
            yield Execution(self, worker, MetadataTool(self.authority, host.verify, provider))
        finally:
            try:
                self.cancel("owner")
            finally:
                host.close()


@dataclass
class Execution:
    """Trusted relay. The specialist can supply only the resource argument."""

    review: Review
    worker: StreamWorker
    tool: MetadataTool

    def read(self):
        args = self.worker.exchange({"resource": self.review.resource})
        if type(args) is not dict or set(args) != {"resource"}:
            raise PermissionError("Invalid specialist request")
        return self.tool.invoke(self.worker.channel, {
            "handle": self.review._handle, "action": "metadata.read", **args,
        })
