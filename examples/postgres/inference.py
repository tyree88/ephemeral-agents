"""Shared local llama-server lifecycle and fixed loopback endpoint."""

import json
import socket
import subprocess
import time
from contextlib import contextmanager
from http.client import HTTPConnection


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Ambiguous model response")
        result[key] = value
    return result


def completion(port, payload, on_sent=None):
    # Only this fixed endpoint is reachable via the relay.
    body = {"messages": payload["messages"], "temperature": 0, "max_tokens": 128}
    if "tools" in payload:
        body["tools"] = payload["tools"]
    client = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        client.request("POST", "/v1/chat/completions", json.dumps(body),
                       {"Content-Type": "application/json"})
        if on_sent:
            on_sent()
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Local inference failed (HTTP {response.status})")
        data = response.read(65537)
        if len(data) > 65536:
            raise ValueError("Oversized model response")
        return json.loads(data, object_pairs_hook=unique_fields)
    finally:
        client.close()


@contextmanager
def model(path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = ["llama-server", "-m", path, "--host", "127.0.0.1", "--port", str(port),
               "--jinja", "--reasoning", "off", "-c", "2048", "--no-ui", "--log-disable"]
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("Check the model file, llama-server version")
                health = HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    health.request("GET", "/health")
                    if health.getresponse().status == 200:
                        break
                except OSError:
                    pass
                finally:
                    health.close()
                time.sleep(0.5)
            else:
                raise TimeoutError("Local model did not start")
            yield port
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
