"""Local commissioning example. Only the trusted host calls this module."""

import secrets
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from weakref import WeakSet

from authorization import Authority, MetadataTool
from workers import Host, StreamWorker

MAX_REPLY = 128  # Fixed protocol messages fit inside this byte limit, including newline.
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
        self._channels = WeakSet()

    def _claim_channel(self, worker):
        # A liveness handshake can be repeated. A private channel cannot be reassigned.
        with self._lock:
            if worker.channel in self._channels:
                raise PermissionError("Channel already bound")
            self._channels.add(worker.channel)
        return worker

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
                review = Review(self, key, proposal, seconds) if allow else None
                self._decisions[key] = scope, review
            original, review = self._decisions[key]
            if scope != original:
                raise ValueError("Conflicting owner request")
            return review


class PublicationDenied(PermissionError):
    """The assignment closed before the publication decision."""


class UnsupportedFinding(PermissionError):
    """The finding contradicts the observed region."""


class Review:
    """Host-only state for a single owner decision."""

    def __init__(self, commissioner, key, proposal, seconds):
        self._commissioner = commissioner
        self.resource = proposal.resource
        self.recipient = proposal.recipient
        self.alias = secrets.token_hex(12)
        # Start the clock at approval. The reserved alias has no channel yet.
        self.authority = Authority({("owner", self.alias, self.resource)}, commissioner.clock)
        self._handle = self.authority.approve(
            "owner", worker=self.alias, recipient=self.alias, resource=self.resource,
            action=proposal.action, duration=seconds, request_key=key,
        )
        self._lock = Lock()
        self._claimed = False

    def releases(self):
        return [event["request_id"] for event in self.authority.events
                if event["phase"] == "release" and event["decision"] == "allow"]

    def cancel(self, actor):
        return self.authority.close(actor, self._handle, "cancelled")

    def complete(self):
        # The authority lock orders publication against cancellation and expiry.
        if self.authority.close("owner", self._handle, "completed") != "completed":
            raise PublicationDenied("Publication denied")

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
        host = Host(lambda alias: self._commissioner._claim_channel(launch(alias)))
        try:
            worker = host.start(self.alias)
            if worker.exchange("ready", limit=MAX_REPLY) != "ready":
                raise PermissionError("Unexpected worker")
            self.authority.authorize(host.verify(worker.channel), self._handle, "metadata.read",
                                     self.resource, self.alias, "bind")
            yield Execution(self, worker, MetadataTool(self.authority, host.verify, provider))
        finally:
            try:
                self.cancel("owner")
            finally:
                failure = sys.exception()
                try:
                    host.close()
                except Exception:
                    if failure is None:
                        raise
                    failure.add_note("Worker cleanup also failed. Check the local fixture.")


@dataclass
class Execution:
    """Trusted relay. The specialist can supply only the resource argument."""

    review: Review
    worker: StreamWorker
    tool: MetadataTool
    _delivery: Lock = field(default_factory=Lock, init=False)

    def _read(self):
        args = self.worker.exchange({"resource": self.review.resource}, limit=MAX_REPLY)
        if type(args) is not dict or set(args) != {"resource"}:
            raise PermissionError("Invalid specialist request")
        return self.tool.invoke(self.worker.channel, {
            "handle": self.review._handle, "action": "metadata.read", **args,
        })

    def _assess(self):
        result = self._read()
        reply = self.worker.exchange(result, limit=MAX_REPLY)
        if (type(reply) is not dict or set(reply) != {"matches_east"}
                or type(reply["matches_east"]) is not bool):
            raise PermissionError("Invalid finding")
        # Schema validation alone cannot catch a stale but well-formed answer.
        if reply["matches_east"] != (result["region"] == "east"):
            raise UnsupportedFinding("Unsupported finding")
        return Finding(**reply)

    def deliver(self, recipient):
        if recipient != self.review.recipient:
            raise PermissionError("Wrong recipient")
        # Only one exchange at a time on this private stream.
        with self._delivery:
            finding = self._assess()
            if self.tool.verify(self.worker.channel) != self.review.alias:
                raise PermissionError("Worker exited")
            self.review.complete()
            return finding


@dataclass(frozen=True)
class Finding:
    matches_east: bool
