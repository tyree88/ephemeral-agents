# Disposable SPIRE lab

From the repository root, run `./lab/run.sh health` with Docker configured for Linux containers. The image build downloads pinned public layers. The running container has no network beyond loopback, a read-only filesystem and temporary storage in memory. Docker removes it on exit, including after failed startup. Interrupt with Ctrl-C. The build cache stays local.

The container runs SPIRE Server, Agent and the trusted tool as root. Root is required here to launch distinct Unix users. No host PID namespace, privileged mode, host Docker socket or published port is needed. The agent joins via a one-use token and a pinned local bundle. Only the public Workload API socket is intended for workers. The server admin socket, token and runtime state stay inside the container.

The Unix attestor matches UID 0 to the tool, 10001 to worker A and 10002 to worker B. UID 10003 is unregistered. Each run creates a fresh trust root for `lab.test`. Treat every process with a registered UID as trusted for that workload. This is a single-node test fixture.

## Reproduce the comparison

Run these separately from the repository root. Only the third command uses SPIRE.

| Command | Tested configuration | Result |
| --- | --- | --- |
| `python3 -m unittest discover -s tests -v` | macOS arm64, Python 3.12.3 | 16 shared + 1 host binding |
| `python3 -m unittest discover -s tests -p docker_suite.py -v` | Docker Engine 29.10.1, BusyBox 1.37.0 | 16 shared + 1 worker exit |
| `./lab/run.sh` | Docker Engine 29.10.1, Linux arm64, Python 3.12.16, SPIRE 1.16.1 | 16 shared + 4 peer checks + 4 lifecycle checks |

All three paths deny a copied handle before storage. The four reads across cancellation make 1, 0, 1, 1 calls. Frozen permissions give 1, 1, 1, 1. The [shared cases](../tests/test_authorization.py) drive the same host policy. No cloud account or cluster is involved.

## What the lab proves

The SPIRE CLI fetches X.509-SVIDs and bundles from the Workload API under each Unix UID. Python TLS verifies the chain and the expected SPIFFE URI in each direction. The host also pins the process and gives it a private socket. Only the host can bind a new execution. Assignment decisions remain in [authorization.py](../authorization.py).

- A health check can pass before workload registration propagates. Register under the attested agent ID and wait for a real SVID. An unregistered UID must fail.
- Each test launches fresh processes. This costs startup time and isolates binding changes. The Docker launcher waits for attach before teardown to avoid deleting a worker still starting.
- The lab requests 30-second certificates and polls for a different serial and expiry on reconnect for up to 75 seconds. Fetching credentials via a CLI is simple but adds subprocess overhead. This test covers renewal on reconnect. It does not implement continuous bundle updates or certificate hot reload.
- Two simultaneous workers with the same SPIFFE ID each succeed with their own handle and fail with the other’s. The old and replacement processes can receive the same SPIFFE ID. A private launcher channel supplies continuity here. A remote deployment would need independently verified instance evidence. A valid credential alone never grants storage access.

Only synthetic data crosses the test channels. Do not put real data in the mounted test or lab directories. The default command runs setup, tests and automatic teardown in one container. The health command exits after setup and its negative check.
