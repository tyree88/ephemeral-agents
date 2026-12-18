"""Local trusted host. Only the supervisor has the control pipe."""

import json
import os
import select
import socket
import sqlite3
import struct
import sys
import time
from contextlib import ExitStack, closing

from authorization import Authority, MetadataTool
from examples.postgres.agent import unique_fields
from examples.postgres.fixture import fixture
from storage import MeasuredStorage
import live
import release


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


INVENTORIES = {"release": ["build", "backup"], "order": ["stock", "pickup"]}


class Host:
    def __init__(self, listener, cleanup, postgres=False, example="storage", preset="standard"):
        if example != "storage" and postgres:
            raise ValueError("Synthetic example only")
        if example not in INVENTORIES and (example != "storage" or preset != "standard"):
            raise ValueError("Invalid scenario")
        self.tasks = {}
        self.quantity = 3
        if example == "release":
            build, age = {"standard": ("passed", 32), "fresh": ("passed", 24),
                          "late": ("passed", 25), "failed": ("failed", 24)}[preset]
            self.tasks = {"a": ("build", build), "b": ("backup", age)}
        elif example == "order":
            self.quantity, slots = {"standard": (3, 1), "two": (2, 1), "closed": (2, 0)}[preset]
            self.tasks = {"a": ("stock", 2), "b": ("pickup", slots)}
        self.field = "status" if self.tasks else "region"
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
        if self.tasks:
            self.permissions = {("owner", alias, task[0]) for alias, task in self.tasks.items()}
        self.clock = lambda: time.monotonic() if self.frozen is None else self.frozen
        self.authority = LabAuthority(self.permissions, self.clock)
        self.tool = MetadataTool(self.authority, self.verify, self.lookup, field=self.field)

    def open_recovery(self, path, conflict):
        from _sqlite_approval import _SQLiteApprovals

        if conflict:
            # Only the supervisor supplies this disposable copy of a closed store.
            with closing(sqlite3.connect(path)) as db, db:
                if db.execute("UPDATE assignments SET state='active' WHERE state='cancelled'").rowcount != 1:
                    raise ValueError("Missing cancelled fixture")
        self.authority = _SQLiteApprovals(path, self.permissions, self.clock)
        self.cleanup.callback(self.authority.shutdown)
        self.tool = MetadataTool(self.authority, self.verify, self.lookup)

    def receipt(self):
        # Private owner projection. Never send journal snapshots to a worker.
        with closing(sqlite3.connect(self.authority.path)) as db:
            row = db.execute("""SELECT reference FROM events WHERE phase='approve'
                                ORDER BY revision LIMIT 1""").fetchone()
            phases = [r[0] for r in db.execute(
                "SELECT phase FROM events WHERE reference=? ORDER BY revision", row)]
            if phases != ["approve", "invoke", "release", "cancelled"]:
                raise ValueError("Unexpected history")
            self.handles["receipt"] = row[0]
            return {"reference": row[0], "cancelled": True}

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
        alias = self.authority.events[-1]["principal"]
        if self.tasks:
            result = {"status": self.tasks[alias][1]}
        elif self.storage:
            result = self.storage.lookup(alias, resource, request_id)
        else:
            result = {"region": {"alpha": "east", "beta": "west"}[resource]}
        # This local scenario commits cancellation after I/O and before release.
        if self.interrupt:
            self.authority.close("owner", self.interrupt, "cancelled")
        return result

    def approve(self, alias, resource, key, duration=300):
        if self.verify(self.channels[alias]) != alias or ("owner", alias, resource) not in self.permissions:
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
        resource = self.tasks[alias][0] if self.tasks else "alpha"
        if self.port:
            session = live.Session(self.port)
            if request != {"select": resource}:
                raise ValueError
            try:
                selection = release.select(session, resource) if self.tasks else session.select(resource)
                if selection != {"resource": resource}:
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
        prior_events = len(self.authority.events)
        self.interrupt = message["handle"] if checkpoint == "afterSQL" else None
        try:
            result = self.tool.invoke(channel, message)
        except PermissionError:
            result = {"denied": True}
        finally:
            self.interrupt = None
        if len(self.authority.events) == prior_events:
            # A fenced authority can deny before it can record a decision.
            channel.sendall(b'{"denied":true}\n')
            return {"reads": len(self.reads) - before, "released": False, "blocked": True}
        event = self.authority.events[-1]
        admitted = event["phase"] == "release"
        reads = (self.storage.reconcile(alias, event["request_id"], admitted) if self.storage
                 else len(self.reads) - before)
        effects = {"reads": reads, "released": False,
                   "reason": event["reason"], "request": event["request_id"]}
        # A transport failure must not erase a confirmed provider read.
        try:
            channel.sendall(json.dumps(result).encode() + b"\n")
            if self.field in result:
                effects["released"] = True
                expected = release.expected(resource, result["status"], self.quantity) if self.tasks else result["region"] == "east"
                if self.port:
                    if self.tasks:
                        value = result["status"]
                        failure = live.assess_release(session, channel, self.receive, resource, value, expected, self.quantity)
                    else:
                        failure = live.assess(session, channel, self.receive, result["region"])
                    if failure:
                        return dict(effects, inference=failure)
                self.evidence[alias, key] = (event["request_id"], expected)
        except (ValueError, OSError):
            channel.close()
            return dict(effects, disconnected=True)
        return effects

    def publish(self, alias, key, claim, request):
        evidence = self.evidence.pop((alias, key), None)
        if (type(claim) is not bool or evidence != (request, claim)
                or self.verify(self.channels[alias]) != alias or getattr(self.authority, "unavailable", False)):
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
            self.tool = MetadataTool(self.authority, self.verify, self.lookup, field=self.field)
            return {}
        if op == "receipt" and hasattr(self.authority, "path"):
            return self.receipt()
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
            if sys.argv[2] in INVENTORIES:
                port, error = live.start_model(cleanup)
                if not error:
                    inventory = INVENTORIES[sys.argv[2]]
                    try:
                        if not release.propose(live.Session(port), inventory):
                            error = "no_proposal"
                    except live.ModelError as exc:
                        error = live.reason(exc)
            else:
                port, error = live.start(cleanup)
            if error:
                print(json.dumps({"inference": error}), flush=True)
                return
        preset = sys.argv[sys.argv.index("--preset") + 1] if "--preset" in sys.argv else "standard"
        host = Host(listener, cleanup, "--postgres" in sys.argv, sys.argv[2], preset)
        if "--recovery" in sys.argv:
            host.open_recovery(sys.argv[sys.argv.index("--recovery") + 1], "--conflict" in sys.argv)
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
