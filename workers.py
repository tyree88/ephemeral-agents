"""Host-owned worker bindings and optional Docker transport."""

import json
import select
import subprocess
from contextlib import ExitStack, suppress


IMAGE = "busybox@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028"


def docker(*args):
    timeout = 180 if args[0] == "create" else 30
    return subprocess.check_output(["docker", *args], text=True, timeout=timeout).strip()


class StreamWorker:
    def exchange(self, value, *, limit=-1):
        if self.process.poll() is not None:
            raise BrokenPipeError("Worker already exited")
        self.process.stdin.write(json.dumps(value).encode() + b"\n")
        self.process.stdin.flush()
        if not select.select([self.channel], [], [], 10)[0]:
            raise TimeoutError("No worker response")
        line = self.channel.readline(limit)
        if not line.endswith(b"\n"):
            raise PermissionError("Incomplete or oversized worker reply")
        return json.loads(line)


class DockerWorker(StreamWorker):
    """The trusted host attaches to a specific container ID, never a worker-supplied name."""

    def __init__(self, image=IMAGE, command=("cat",)):
        self.instance_id = docker(
            "create", "-i", "--network=none", "--read-only", "--cap-drop=ALL",
            "--user=65534:65534", image, *command,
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

    def invoke(self, tool, message):
        request = self.exchange(message)
        # A dead stream cannot acknowledge denial. Only relay authorized results.
        result = tool.invoke(self.channel, request)
        return self.exchange(result)

    def close(self):
        try:
            docker("rm", "-f", self.instance_id)
        finally:
            # An exit racing a buffered write can surface again when stdin closes.
            with suppress(BrokenPipeError), self.process:
                self.process.kill()


class Host:
    """One test owns its bindings. A retired worker alias cannot be recycled."""

    def __init__(self, launch):
        self.launch = launch
        self._workers = {}
        self._instances = {}
        self._cleanup = ExitStack()

    def start(self, alias):
        if alias in self._workers:
            raise ValueError("Use a fresh worker alias")
        client = self.launch(alias)
        self._cleanup.callback(self.retire, alias)
        self._workers[alias] = client
        self._instances[alias] = client.instance_id
        return client

    def worker(self, alias):
        return self._workers[alias]

    def unbind(self, alias):
        # Leave the channel open so an in-flight read can finish without releasing data.
        self._instances.pop(alias, None)

    def retire(self, alias):
        self.unbind(alias)
        client = self._workers[alias]
        if client is not None:
            self._workers[alias] = None  # Reserve the alias even after its worker exits.
            client.close()

    def verify(self, channel):
        if channel is None:
            return None
        matches = []
        for alias, instance in self._instances.items():
            client = self._workers[alias]
            if instance is not None and client.instance_id == instance and client.proves(channel):
                matches.append(alias)
        return matches[0] if len(matches) == 1 else None

    def close(self):
        self._instances.clear()
        self._cleanup.close()
