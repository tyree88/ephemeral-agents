"""Local trusted host. Only the supervisor has the control pipe."""

import json
import os
import select
import socket
import struct
import sys
import time
from contextlib import ExitStack

from authorization import Authority, MetadataTool
from examples.postgres.agent import unique_fields
from examples.postgres.fixture import fixture
from storage import MeasuredStorage
import live


def peer(channel):
    if sys.platform == "linux":
        pid, uid, _ = struct.unpack("3i", channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        return pid, uid
    if sys.platform == "darwin":
        # Darwin SOL_LOCAL, LOCAL_PEERPID and xucred from LOCAL_PEERCRED.
        pid = channel.getsockopt(0, 2)
        _, uid = struct.unpack_from("II", channel.getsockopt(0, 1, 128))
        return pid, uid
    raise OSError("Unsupported local credential mechanism")


class LabAuthority(Authority):
    unavailable = False

    def authorize(self, *args, **kwargs):
        if self.unavailable:
            raise ConnectionError
        return super().authorize(*args, **kwargs)


class Host:
    def __init__(self, listener, cleanup, postgres=False):
        self.listener = listener
        self.cleanup = cleanup
        self.port = None
        self.channels = {}
        self.handles = {}
        self.deadlines = {}
        self.evidence = {}
        self.reads = []
        self.storage = MeasuredStorage(cleanup.enter_context(fixture())) if postgres else None
        self.frozen = None
        self.fault = None
        self.interrupt = None
        self.permissions = {("owner", alias, resource) for alias in ("a", "b", "c")
                            for resource in ("alpha", "beta")}
        self.clock = lambda: time.monotonic() if self.frozen is None else self.frozen
        self.authority = LabAuthority(self.permissions, self.clock)
        self.tool = MetadataTool(self.authority, self.verify, self.lookup)

    def bind(self, alias, pid):
        channel, _ = self.listener.accept()
        self.cleanup.callback(channel.close)
        channel.settimeout(5)
        if alias in self.channels or peer(channel) != (pid, os.getuid()):
            channel.close()
            raise PermissionError
        self.channels[alias] = channel
        return {"bound": True}

    def verify(self, channel):
        # A closed stream or extra pipelined bytes make this turn ambiguous.
        if self.fault == "verifier":
            raise OSError("Verifier unavailable")
        if channel.fileno() < 0 or select.select([channel], [], [], 0)[0]:
            return None
        return next((alias for alias, sock in self.channels.items() if sock is channel), None)

    def lookup(self, resource, request_id):
        self.reads.append(request_id)
        result = (self.storage.lookup(self.authority.events[-1]["principal"], resource, request_id) if self.storage
                  else {"region": {"alpha": "east", "beta": "west"}[resource]})
        # This local scenario commits cancellation after I/O and before release.
        if self.interrupt:
            self.authority.close("owner", self.interrupt, "cancelled")
        return result

    def approve(self, alias, resource, key, duration=300):
        if self.verify(self.channels[alias]) != alias or resource not in ("alpha", "beta"):
            raise PermissionError
        handle = self.authority.approve("owner", worker=alias, action="metadata.read",
                                        resource=resource, recipient=alias, duration=duration,
                                        request_key=key)
        self.handles[key] = handle
        deadline = self.deadlines.setdefault(key, int((time.time() + duration) * 1000))
        return {"approved": True, "deadline": deadline}

    @staticmethod
    def receive(channel):
        with channel.makefile("rb", buffering=0) as stream:
            line = stream.readline(256)
        if not line.endswith(b"\n"):
            raise ValueError
        return json.loads(line, object_pairs_hook=unique_fields)

    def read(self, alias, key, checkpoint=None):
        channel = self.channels[alias]
        self.evidence.pop((alias, key), None)
        request = self.receive(channel)
        if self.port:
            session = live.Session(self.port)
            if request != {"select": "alpha"}:
                raise ValueError
            try:
                selection = session.select("alpha")
                if selection != {"resource": "alpha"}:
                    raise live.ModelError("Invalid or missing tool call")
            except live.ModelError as error:
                channel.sendall(b'{"inconclusive":true}\n')
                return {"reads": 0, "released": False, "inference": live.reason(error)}
            channel.sendall(json.dumps(selection).encode() + b"\n")
            request = self.receive(channel)
            if request != selection:
                raise ValueError
        if type(request) is not dict or set(request) != {"resource"}:
            raise ValueError
        message = dict(request, handle=self.handles.get(key, ""), action="metadata.read")
        before = len(self.reads)
        self.interrupt = message["handle"] if checkpoint == "afterSQL" else None
        try:
            result = self.tool.invoke(channel, message)
        except PermissionError:
            result = {"denied": True}
        finally:
            self.interrupt = None
        event = self.authority.events[-1]
        admitted = event["phase"] == "release"
        reads = (self.storage.reconcile(alias, event["request_id"], admitted) if self.storage
                 else len(self.reads) - before)
        channel.sendall(json.dumps(result).encode() + b"\n")
        effects = {"reads": reads, "released": "region" in result,
                   "reason": event["reason"], "request": event["request_id"]}
        if "region" in result:
            expected = result["region"] == "east"
            if self.port:
                if self.receive(channel) != {"compare": result["region"]}:
                    raise ValueError
                try:
                    claim = session.compare(result["region"], "east")
                    if claim != expected:
                        raise live.ModelError("Unsupported assessment")
                    channel.sendall(json.dumps({"matchesEast": claim}).encode() + b"\n")
                except live.ModelError as error:
                    channel.sendall(b'{"inconclusive":true}\n')
                    return dict(effects, inference=live.reason(error))
            self.evidence[alias, key] = (event["request_id"], expected)
        return effects

    def publish(self, alias, key, claim, request):
        evidence = self.evidence.pop((alias, key), None)
        if (type(claim) is not bool or evidence != (request, claim)
                or self.verify(self.channels[alias]) != alias or self.authority.unavailable):
            raise PermissionError
        state = self.authority.close("owner", self.handles[key], "completed")
        return {"published": state == "completed", "state": state}

    def command(self, op, **params):
        # Only the private test driver can change the clock or inject an outage.
        if op == "freeze":
            self.frozen = params["at"]
            return {}
        if op == "fault":
            self.fault = params.get("kind")
            self.authority.unavailable = self.fault == "authority"
            return {}
        if op == "restart":
            self.evidence.clear()
            self.authority = LabAuthority(self.permissions, self.clock)
            self.tool = MetadataTool(self.authority, self.verify, self.lookup)
            return {}
        if op == "counts" and self.storage:
            return self.storage.counts()
        if op == "cancel":
            return {"state": self.authority.close(params.get("owner", "owner"), self.handles[params["key"]], "cancelled")}
        if op == "retire":
            self.channels[params["alias"]].close()
            return {"retired": True}
        actions = {"bind": self.bind, "approve": self.approve, "read": self.read, "publish": self.publish}
        return actions[op](**params)


def main(path):
    with ExitStack() as cleanup:
        listener = cleanup.enter_context(socket.socket(socket.AF_UNIX))
        listener.bind(path)
        listener.listen()
        listener.settimeout(5)
        port = None
        if "--live" in sys.argv:
            port, error = live.start(cleanup)
            if error:
                print(json.dumps({"inference": error}), flush=True)
                return
        host = Host(listener, cleanup, "--postgres" in sys.argv)
        host.port = port
        if "--north" in sys.argv:
            host.storage.lab.admin("UPDATE records SET region='north' WHERE resource='alpha'")
        print(json.dumps({"ready": True, "probe": host.storage.address if host.storage else None}), flush=True)
        for line in sys.stdin:
            try:
                result = host.command(**json.loads(line))
            except (KeyError, ValueError, TypeError, PermissionError):
                result = {"rejected": True}
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
