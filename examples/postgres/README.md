# Revoke a PostgreSQL read while the agent stays online

Run from the repository root with Python 3.12, a POSIX shell and Docker running Linux containers. The first run downloads pinned PostgreSQL and Python images. No paid inference, cloud credentials, cluster, SPIRE or persistent database is required.

## Check the database first

```sh
python3 examples/postgres/fixture.py
examples/postgres/run.sh
```

The first command checks readiness, seeds two rows and verifies privileges. The second runs eight direct tests and one [dynamic delegation check](../delegation/README.md) using disposable fixtures. See [which safeguards the tests caught when deliberately broken](MUTATIONS.md). Expect zero reads on a denial before admission and one read with no result if the owner cancels after the lookup. [Hosted direct checks](https://github.com/tyree88/ephemeral-agents/actions/runs/49782622134) run independently of model inference.

## Run the agent

Install [llama.cpp](https://github.com/ggml-org/llama.cpp) with `llama-server` on your PATH. On macOS with Homebrew, use `brew install llama.cpp`. Check `llama-server --version` before running. The commands below use curl and shasum to fetch and verify a [Qwen3 0.6B Q4_K_M model](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF) of about 397 MB.

```sh
mkdir -p .scratch
curl -fL --retry 2 https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/50968a4468ef4233ed78cd7c3de230dd1d61a56b/Qwen3-0.6B-Q4_K_M.gguf -o .scratch/qwen.gguf &&
echo 'ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a  .scratch/qwen.gguf' | shasum -a 256 -c - &&
examples/postgres/demo.sh
```

Press Enter at each owner checkpoint. Use `examples/postgres/demo.sh --auto` to advance automatically. To reuse the same verified file elsewhere, set `MODEL_PATH` to its absolute path. Approvals last 300 seconds. Restart if you pause past expiry.

The demo starts a loopback model server on an available port and two long-lived networkless workers. Each worker runs the [agent loop](agent.py), asks the model for a tool call and sends the result back for a final answer. The host relays inference to a fixed endpoint. Every turn starts with fresh messages. A skipped call is inconclusive and gets one retry. An unexpected target or an incorrect decision, result or query count fails the run. No scripted fallback supplies model arguments.

## Observed live run

Clean checkout on macOS arm64 with 32 GB RAM, Docker Engine 29.10.1, PostgreSQL 17.10, Python 3.12.3 on the host and 3.12.16 in the worker, llama-server build 12359 (`b1b770d90`). With images and weights cached, fixture setup and teardown took 1.36 seconds. Direct checks took 12.12 seconds. The entire walkthrough with automatic Enter inputs took 4.37 seconds. These timings exclude installation and download. Other hardware and model versions remain unverified.

All six turns selected `read_region` on the first attempt. No turns were skipped. The last column records the tool result released to the worker, independent of the model’s wording.

| Worker | Resource and event | Decision | Reason | New lookups | Region released |
| --- | --- | --- | --- | ---: | --- |
| A | alpha before approval | deny | unknown_assignment | 0 | — |
| A | alpha approved | allow | approved | 1 | east |
| A | beta outside scope | deny | outside_assignment | 0 | — |
| A | alpha changed to north, then revoked | deny | cancelled | 0 | — |
| B | alpha under independent approval | allow | approved | 1 | north |
| A | alpha under fresh approval | allow | approved | 1 | north |

The operator changes the row before revocation. A remembered answer cannot prove a new read. [PostgreSQL statistics](fixture.py) count completed lookups for the reader and the fixed lookup alias. The host samples before and after each serial turn. The counter excludes setup and measurement queries and cannot attribute concurrent reads. The provider records the host request ID separately.

## Connect an existing agent

Reuse the [gateway](gateway.py) at the trusted host. The agent can supply one resource name. Keep the channel, handle, approval and action under host control. For a minimal direct probe, run this from the repository root.

```sh
PYTHONPATH=.:examples/postgres python3 - <<'PY'
from fixture import fixture
from gateway import Gateway

with fixture() as lab:
    gateway = Gateway(lab.reader)
    try:
        worker = gateway.host.start("a")
        handle = gateway.approve("a", "first")
        arguments = worker.exchange({"resource": "alpha"})
        print(gateway.invoke(worker.channel, handle, arguments))
        gateway.authority.close("owner", handle, "cancelled")
    finally:
        gateway.host.close()
PY
```

Expect `{'region': 'east'}`. In your integration, take arguments from the tool call on that worker’s authenticated channel. Replace the [worker program](agent.py) to run your own loop and preserve the [host checks](../../workers.py). Keep operator commands separate. A denied call raises `PermissionError`. Missing data and database failures raise a generic `Unavailable`.

## Trust and cleanup

- The trusted operator owns Docker, seeds and measures the fixture and changes the synthetic row. The runtime tool uses a separate reader with SELECT on a two-column view. It can still read both rows after an assignment ends. The tool enforces per-worker access. The database enforces reader privileges.
- Workers have no network, database password, Docker socket or host mount. The host passes JSON over private streams. The direct test attempts a connection to the actual database IP and verifies a successful lookup through the tool. This assumes a trusted host and daemon. A compromised host is outside the demonstration.
- Per-call Docker inspection and a new psql process keep database drivers out of the core and add latency. Use this fixture for synthetic data. Credentials in container environments are visible to Docker administrators.
- Normal exit and handled errors remove the run’s containers, anonymous volumes and network. Ctrl-C stops the walkthrough. A hard kill can interrupt cleanup. Check the run-specific resources before removing any leftovers. Cached Docker images and the ignored model file remain for reuse.
