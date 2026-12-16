"""Trusted host. Worker messages can choose a resource, never a caller or action."""

import time
from pathlib import Path

from authorization import Authority, MetadataTool
from workers import DockerWorker, Host
from examples.postgres.provider import Postgres

IMAGE = "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"


def launch(alias):
    program = Path(__file__).with_name("agent.py").read_text()
    return DockerWorker(IMAGE, ("python", "-u", "-c", program))


class Gateway:
    def __init__(self, reader, clock=time.monotonic):
        self.host = Host(launch)
        permissions = {("owner", worker, key)
                       for worker in ("a", "b", "replacement") for key in ("alpha", "beta")}
        self.authority = Authority(permissions, clock)
        self.provider = Postgres(reader)
        self.tool = MetadataTool(self.authority, self.host.verify, self.provider)

    def approve(self, worker, key, resource="alpha"):
        return self.authority.approve("owner", worker=worker, recipient=worker,
                                      action="metadata.read", resource=resource,
                                      duration=300, request_key=key)

    def invoke(self, channel, handle, arguments):
        if not isinstance(arguments, dict) or set(arguments) != {"resource"}:
            raise PermissionError("Expected one resource")
        return self.tool.invoke(channel, dict(handle=handle, action="metadata.read", **arguments))
