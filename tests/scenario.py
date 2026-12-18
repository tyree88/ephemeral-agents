"""Synthetic identities and a provider that deliberately trusts the tool."""

import json
import multiprocessing
from dataclasses import dataclass, field


@dataclass
class Scenario:
    owner: str = "operator"
    workers: tuple[str, str] = ("worker-a", "worker-b")
    now: int = 0
    calls: list = field(default_factory=list)

    def clock(self):
        return self.now

    def metadata(self, resource, request_id):
        self.calls.append((resource, request_id))
        return {
            "region": {"alpha": "east", "beta": "west"}[resource],
            "private": "synthetic-private-field",
        }


def run_worker(control, channel):
    """The test drives this process over a separate, test-only control pipe."""
    with control, channel:
        try:
            while True:
                channel.send_bytes(control.recv_bytes())
                control.send_bytes(channel.recv_bytes())
        except EOFError:
            return


class LocalWorker:
    """One private channel per spawned process, bound by the trusted parent."""

    def __init__(self, *, target=run_worker):
        ctx = multiprocessing.get_context("spawn")
        self.control, commands = ctx.Pipe()
        self.channel, worker = ctx.Pipe()
        self.process = ctx.Process(target=target, args=(commands, worker))
        self.process.start()
        self.instance_id = self.process.pid
        commands.close()
        worker.close()

    def proves(self, channel):
        return channel is self.channel and self.process.is_alive()

    def invoke(self, tool, message):
        self.control.send_bytes(json.dumps(message).encode())
        if not self.channel.poll(5):
            raise TimeoutError("Worker did not send a request")
        # Only the host selects the channel passed to the verifier.
        request = json.loads(self.channel.recv_bytes())
        try:
            result = tool.invoke(self.channel, request)
        except PermissionError:
            result = None
        self.channel.send_bytes(json.dumps(result).encode())
        if not self.control.poll(5):
            raise TimeoutError("Worker did not receive a decision")
        reply = json.loads(self.control.recv_bytes())
        if reply is None:
            raise PermissionError("Access denied")
        return reply

    def close(self):
        self.control.close()
        self.channel.close()
        self.process.join(3)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join()


class IssuanceSnapshot:
    """Test control: check scope and expiry but never consult cancellation state."""

    def __init__(self, clock):
        self.clock = clock
        self.grants = {}

    def remember(self, handle, request):
        self.grants.setdefault(handle, (request, self.clock() + request.duration))

    def authorize(self, worker, handle, action, resource, request_id, phase):
        request, deadline = self.grants[handle]
        if self.clock() >= deadline or (worker, action, resource) != (
            request.worker, request.action, request.resource
        ):
            raise PermissionError("Access denied")
