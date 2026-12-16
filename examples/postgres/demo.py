"""Trusted operator and a fixed loopback relay for the isolated agent."""

import json
import subprocess
import sys
import time
from contextlib import contextmanager
from http.client import HTTPConnection

from fixture import fixture
from gateway import Gateway


def model_request(payload):
    # Only this fixed endpoint is reachable via the relay.
    body = {"messages": payload["messages"], "temperature": 0, "max_tokens": 128}
    if "tools" in payload:
        body["tools"] = payload["tools"]
    client = HTTPConnection("127.0.0.1", 18089, timeout=30)
    try:
        client.request("POST", "/v1/chat/completions", json.dumps(body),
                       {"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Local inference failed (HTTP {response.status})")
        return json.load(response)["choices"][0]["message"]
    finally:
        client.close()


@contextmanager
def model(path):
    command = ["llama-server", "-m", path, "--host", "127.0.0.1", "--port", "18089",
               "--jinja", "--reasoning", "off", "-c", "2048", "--no-ui", "--log-disable"]
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("Check the model file, llama-server version and port 18089")
                health = HTTPConnection("127.0.0.1", 18089, timeout=2)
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
            yield
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def turn(lab, gateway, worker, handle, resource):
    question = f"What is the current region of {resource}?"
    for attempt in (1, 2):
        prompt = worker.exchange({"ask": question})
        action = worker.exchange(model_request(prompt))
        if action.get("skipped"):
            print(f"model attempt {attempt}: no usable tool call, inconclusive")
            continue
        if action.get("arguments") != {"resource": resource}:
            raise RuntimeError("Model selected unexpected arguments")
        before = lab.lookups()
        try:
            result = gateway.invoke(worker.channel, handle, action["arguments"])
        except PermissionError:
            result = {"error": "denied"}
        event = gateway.authority.events[-1]
        prompt = worker.exchange(result)
        final = worker.exchange(model_request(prompt))
        if not final.get("answered"):
            raise RuntimeError("Model did not finish the turn")
        delta = lab.lookups() - before
        print(f"model attempt {attempt} | {event['principal']} | {resource} | "
              f"{event['reason']} | reads +{delta} | delivered {result.get('region', 'none')}")
        return event["reason"], delta, result.get("region")
    raise RuntimeError("No model-selected read after two attempts")


if __name__ == "__main__":
    with model(sys.argv[1]), fixture() as lab:
        gateway = Gateway(lab.reader)
        try:
            a = gateway.host.start("a")
            turn(lab, gateway, a, gateway.approve("a", "demo"), "alpha")
        finally:
            gateway.host.close()
