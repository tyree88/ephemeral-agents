"""The host passes private sockets to a child. Both endpoints authenticate with SPIRE."""

import json
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path


WORKLOADS = {"tool": 0, "worker-a": 10001, "worker-b": 10002}


def context(server=False, *, present=True, trust=True):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    if not server:
        ctx.check_hostname = False  # Match the SPIFFE URI instead of a DNS name.
    ctx.verify_mode = ssl.CERT_REQUIRED
    with tempfile.TemporaryDirectory() as directory:
        # SPIRE's CLI is the Workload API client. It runs as the calling workload UID.
        subprocess.run(["spire-agent", "api", "fetch", "x509", "-write", directory],
                       check=True, timeout=5, stdout=subprocess.DEVNULL)
        files = Path(directory)
        if trust:
            ctx.load_verify_locations(files / "bundle.0.pem")
        if present:
            ctx.load_cert_chain(files / "svid.0.pem", files / "svid.0.key")
    return ctx


def matches(channel, role):
    cert = channel.getpeercert()
    uris = [name for kind, name in cert["subjectAltName"] if kind == "URI"]
    return (uris == ["spiffe://lab.test/" + role]
            and time.time() < ssl.cert_time_to_seconds(cert["notAfter"]))


def relay(control, present):
    while True:
        command, fds, _, _ = socket.recv_fds(control, 8192, 1)
        if not command:
            return
        if fds:
            raw = socket.socket(fileno=fds[0])
            raw.settimeout(10)
            channel = context(present=present).wrap_socket(raw)
            if not matches(channel, "tool"):
                raise PermissionError("Unexpected tool")
            stream = channel.makefile("rb")
            control.send(b"ready")
        else:
            channel.sendall(command + b"\n")
            control.send(stream.readline(8192))


class Peer:
    def __init__(self, uid, *, expected, present=True, trust=True):
        self.role = expected
        self.control, child = socket.socketpair(type=socket.SOCK_SEQPACKET)
        self.control.settimeout(10)
        self.channel = None
        with child:
            self.process = subprocess.Popen(
                [sys.executable, __file__, str(child.fileno()), str(present)],
                pass_fds=(child.fileno(),), user=uid, group=uid, extra_groups=[],
            )
        self.instance_id = self.process.pid
        try:
            self.connect(trust)
        except BaseException:
            self.close()
            raise

    def connect(self, trust=True):
        if self.channel:
            self.channel.close()
        raw, child = socket.socketpair()
        with raw, child:
            socket.send_fds(self.control, [b"connect"], [child.fileno()])
            raw.settimeout(10)
            self.channel = context(server=True, trust=trust).wrap_socket(raw, server_side=True)
        if not self.proves(self.channel) or self.control.recv(16) != b"ready":
            raise PermissionError("Unverified peer")

    def proves(self, channel):
        return (channel is self.channel and channel.fileno() >= 0
                and self.process.poll() is None and matches(channel, self.role))

    def invoke(self, tool, message):
        self.control.send(json.dumps(message).encode())
        with self.channel.makefile("rb") as stream:
            request = json.loads(stream.readline(8192))
        try:
            result = tool.invoke(self.channel, request)
        except PermissionError:
            if self.process.poll() is not None:
                raise
            self.channel.sendall(b"null\n")
            if self.control.recv(8192) != b"null\n":
                raise AssertionError("Unexpected denial response")
            raise
        self.channel.sendall(json.dumps(result).encode() + b"\n")
        return json.loads(self.control.recv(8192))

    def close(self):
        if self.channel:
            self.channel.close()
        self.control.close()
        self.process.kill()
        self.process.wait()


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as control:
        relay(control, sys.argv[2] == "True")
