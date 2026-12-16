"""Trusted operator and a fixed loopback relay for the isolated agent."""

import json
import subprocess
import sys
import socket
import time
from contextlib import contextmanager
from http.client import HTTPConnection

from fixture import fixture
from gateway import Gateway


def model_request(port, payload):
    # Only this fixed endpoint is reachable via the relay.
    body = {"messages": payload["messages"], "temperature": 0, "max_tokens": 128}
    if "tools" in payload:
        body["tools"] = payload["tools"]
    client = HTTPConnection("127.0.0.1", port, timeout=30)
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


def invoke_and_reply(gateway, worker, handle, arguments):
    try:
        result = gateway.invoke(worker.channel, handle, arguments)
    except PermissionError as denial:
        result = {"error": "denied"}
        try:
            prompt = worker.exchange(result)
        except (OSError, ValueError):
            # Preserve the authorization failure if the worker cannot receive it.
            raise denial from None
    else:
        prompt = worker.exchange(result)
    return result, prompt


def turn(port, lab, gateway, worker, handle, resource):
    question = f"What is the current region of {resource}?"
    for attempt in (1, 2):
        prompt = worker.exchange({"ask": question})
        action = worker.exchange(model_request(port, prompt))
        if action.get("skipped"):
            print(f"model attempt {attempt}: no usable tool call, inconclusive")
            continue
        if action.get("arguments") != {"resource": resource}:
            raise RuntimeError("Model selected unexpected arguments")
        before = lab.lookups()
        start = len(gateway.authority.events)
        result, prompt = invoke_and_reply(gateway, worker, handle, action["arguments"])
        # The counter and trace both assume one turn at a time. Reject ambiguous evidence.
        checks = [e for e in gateway.authority.events[start:] if e["phase"] in ("invoke", "release")]
        if len({e["request_id"] for e in checks}) != 1:
            raise RuntimeError("Expected exactly one tool invocation")
        event = checks[-1]
        final = worker.exchange(model_request(port, prompt))
        if not final.get("answered"):
            raise RuntimeError("Model did not finish the turn")
        delta = lab.lookups() - before
        print(f"model attempt {attempt} | {event['principal']} | {resource} | "
              f"{event['decision']} | {event['reason']} | reads +{delta} | delivered {result.get('region', 'none')}")
        return event["decision"], event["reason"], delta, result.get("region")
    raise RuntimeError("No model-selected read after two attempts")


def walkthrough(port, lab, gateway, interactive):
    def step(description):
        print(f"\nOwner | {description}", flush=True)
        if interactive:
            input("Press Enter to continue or Ctrl-C to stop. ")

    def expect(worker, handle, resource, reason, region=None):
        outcome = turn(port, lab, gateway, worker, handle, resource)
        decision = "allow" if region is not None else "deny"
        if outcome != (decision, reason, int(region is not None), region):
            raise RuntimeError("Live decision, database count or delivered region differed")

    a = gateway.host.start("a")
    b = gateway.host.start("b")
    step("Try alpha before approval")
    expect(a, "unassigned", "alpha", "unknown_assignment")
    step("Approve alpha for A and B separately. Ask A for alpha and beta.")
    primary = gateway.approve("a", "primary")
    peer = gateway.approve("b", "peer")
    expect(a, primary, "alpha", "approved", "east")
    expect(a, primary, "beta", "outside_assignment")
    step("Change alpha, revoke A and retry with both workers still running")
    lab.admin("UPDATE records SET region='north' WHERE resource='alpha'")
    gateway.authority.close("owner", primary, "cancelled")
    expect(a, primary, "alpha", "cancelled")
    expect(b, peer, "alpha", "approved", "north")
    step("Give A a fresh approval")
    expect(a, gateway.approve("a", "fresh"), "alpha", "approved", "north")


if __name__ == "__main__":
    with model(sys.argv[1]) as port, fixture() as lab:
        gateway = Gateway(lab.reader)
        try:
            walkthrough(port, lab, gateway, "--auto" not in sys.argv)
        finally:
            gateway.host.close()
