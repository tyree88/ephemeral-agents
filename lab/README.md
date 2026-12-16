# Disposable SPIRE lab

From the repository root, run `./lab/run.sh health` with Docker configured for Linux containers. The image build downloads pinned public layers. The running container has no network beyond loopback, a read-only filesystem and temporary storage in memory. Docker removes it on exit, including after failed startup. Interrupt with Ctrl-C. The build cache stays local.

The container runs SPIRE Server, Agent and the trusted tool as root. Root is required here to launch distinct Unix users. No host PID namespace, privileged mode, host Docker socket or published port is needed. The agent joins via a one-use token and a pinned local bundle. Only the public Workload API socket is intended for workers. The server admin socket, token and runtime state stay inside the container.

The Unix attestor matches UID 0 to the tool, 10001 to worker A and 10002 to worker B. UID 10003 is unregistered. Each run creates a fresh trust root for `lab.test`. Treat every process with a registered UID as trusted for that workload. This is a single-node test fixture.
