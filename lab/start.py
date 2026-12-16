"""Disposable single-node lab. All mutable state lives on container tmpfs."""

import json
import subprocess
import sys
import time
from pathlib import Path


def server(*args):
    return subprocess.check_output(["spire-server", *args], text=True, timeout=10)


def ready(process, command):
    for _ in range(80):
        if process.poll() is not None:
            raise RuntimeError("SPIRE exited during startup")
        if subprocess.call(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=5) == 0:
            return
        time.sleep(0.4)
    raise TimeoutError("SPIRE did not become ready")


def start():
    private = Path("/tmp/server")
    private.mkdir(mode=0o700)
    Path("/tmp/agent").mkdir(mode=0o700)
    process = subprocess.Popen(["spire-server", "run", "-config", "lab/server.conf"])
    ready(process, ["spire-server", "healthcheck"])
    (private / "bundle.pem").write_text(server("bundle", "show", "-format", "pem"))
    token = private / "join"
    token.write_text(json.loads(server("token", "generate", "-output", "json"))["value"])
    agent = subprocess.Popen(["spire-agent", "run", "-config", "lab/agent.conf",
                              "-joinTokenFile", str(token), "-logFile", "/tmp/agent/events.log"])
    ready(agent, ["spire-agent", "healthcheck"])
    token.unlink(missing_ok=True)
    [record] = json.loads(server("agent", "list", "-output", "json"))["agents"]
    node = "spiffe://lab.test" + record["id"]["path"]
    for uid, name in [(0, "tool"), (10001, "worker-a"), (10002, "worker-b")]:
        server("entry", "create", "-parentID", node, "-selector", f"unix:uid:{uid}",
               "-spiffeID", f"spiffe://lab.test/{name}", "-x509SVIDTTL", "30")
    ready(agent, ["spire-agent", "api", "fetch", "x509", "-write", "/tmp/server"])
    print("SPIRE Server and Agent ready", flush=True)


if __name__ == "__main__":
    start()
    denied = subprocess.run(["spire-agent", "api", "fetch", "x509"], user=10003,
                            group=10003, extra_groups=[], capture_output=True, timeout=5)
    if denied.returncode == 0 or b"PermissionDenied" not in denied.stderr:
        raise RuntimeError("Unregistered UID did not receive the expected denial")
    print("Unregistered UID denied")
    if sys.argv[1:] != ["health"]:
        subprocess.run([sys.executable, "-m", "unittest", "-v", "identity_cases", "spire_cases"], check=True)
