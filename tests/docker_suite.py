"""Opt-in Docker run. Only synthetic messages cross the attached container stream."""

import json
import select
import subprocess
import unittest

from test_authorization import AuthorizationCases


IMAGE = "busybox@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028"


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=30).strip()


class DockerWorker:
    """The trusted host attaches to a specific container ID, never a worker-supplied name."""

    def __init__(self):
        self.instance_id = docker(
            "create", "-i", "--network=none", "--read-only", "--cap-drop=ALL",
            "--user=65534:65534", IMAGE, "cat",
        )
        try:
            self.process = subprocess.Popen(
                ["docker", "start", "-ai", self.instance_id],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            )
        except OSError:
            docker("rm", "-f", self.instance_id)
            raise
        self.channel = self.process.stdout
        # Even policy-only cases must wait for attach before teardown can remove the container.
        try:
            if self.exchange("ready") != "ready":
                raise RuntimeError("Unexpected worker handshake")
        except BaseException:
            self.close()
            raise

    def proves(self, channel):
        if channel is not self.channel or self.process.poll() is not None:
            return False
        try:
            return docker("inspect", "-f", "{{.State.Running}}", self.instance_id) == "true"
        except subprocess.SubprocessError as error:
            raise OSError("Container verification unavailable") from error

    def exchange(self, value):
        # cat relays one JSON line at a time, just as the local worker relays bytes.
        self.process.stdin.write(json.dumps(value).encode() + b"\n")
        self.process.stdin.flush()
        if not select.select([self.channel], [], [], 10)[0]:
            raise TimeoutError("No container response")
        return json.loads(self.channel.readline())

    def invoke(self, tool, message):
        request = self.exchange(message)
        # A dead stream cannot acknowledge denial. Only relay authorized results.
        result = tool.invoke(self.channel, request)
        return self.exchange(result)

    def close(self):
        try:
            docker("rm", "-f", self.instance_id)
        finally:
            with self.process:
                self.process.kill()


class DockerAuthorizationTests(AuthorizationCases, unittest.TestCase):
    def launch(self, alias):
        return DockerWorker()

    def test_worker_exit_during_read_preserves_denial(self):
        worker = self.host.worker(self.a)

        def stop_during_read(resource, request_id):
            metadata = self.lab.metadata(resource, request_id)
            docker("kill", worker.instance_id)
            worker.process.wait(timeout=5)
            return metadata

        self.tool.provider = stop_during_read
        with self.assertRaises(PermissionError):
            self.read(self.approval())
        self.assertEqual(len(self.lab.calls), 1)
        self.assertEqual(self.auth.events[-1]["phase"], "release")
        self.assertEqual(self.auth.events[-1]["reason"], "wrong_recipient")
