# Ephemeral Agents

**Task-scoped authorization for AI agents.** Give an agent access to one resource for one task, and revoke it while the agent keeps running.

Ephemeral Agents is a **local reference implementation and interactive lab** (not a hosted service or packaged SDK). It enforces live task permissions at the **tool**—the gatekeeper between an AI agent and a database or storage bucket.

[Product requirements](PRD.md) · [Principles](docs/architecture-principles.md) · [Architecture](ARD.md) · [Implementation spec](SPEC.md) · [Build plan](BUILD_PLAN.md)

![Playground showing Agent A revoked with zero new reads while Agent B completes its read](docs/playground-comparison.png)

*Playground view: **Agent A** was revoked mid-run and blocked from reading storage; **Agent B** kept its own approval and delivered a finding.*

---

## The problem & how it works

A standard access token is like a timed badge: once issued, it stays valid until it expires.

- **9:00** — An operator gives an agent 5 minutes to inspect bucket `alpha` (token valid until 9:05).
- **9:02** — The operator cancels the task, while the agent stays online.
- **9:03** — If the tool only checks the badge signature and expiry, the read still succeeds. With Ephemeral Agents, the tool checks the **live assignment** and denies `alpha` immediately—while another agent with its own approval keeps working.

```mermaid
sequenceDiagram
    participant Owner
    participant Agent as Agent A
    participant Tool as Protected Tool
    participant Auth as Authority
    participant Store as Storage (alpha)

    Owner->>Auth: Approve Agent A for alpha (5 min)
    Auth-->>Agent: Opaque handle (not a password)

    Note over Agent,Store: 9:01 — Task active
    Agent->>Tool: Read alpha (handle)
    Tool->>Auth: Check #1: Caller + handle + scope active?
    Auth-->>Tool: Allow
    Tool->>Store: Read metadata
    Store-->>Tool: Region = east
    Tool->>Auth: Check #2: Still active for this recipient?
    Auth-->>Tool: Allow
    Tool-->>Agent: Return region

    Note over Owner,Auth: 9:02 — Owner cancels assignment
    Owner->>Auth: Cancel Agent A's assignment

    Note over Agent,Store: 9:03 — Agent A stays online and retries
    Agent->>Tool: Read alpha (handle)
    Tool->>Auth: Check #1: Active?
    Auth-->>Tool: Deny (cancelled)
    Tool-->>Agent: Denied (0 storage reads)

    opt Restart the local authority
        Note over Tool,Auth: Retire old handles and execution bindings
        alt Default memory
            Note over Auth: No prior history
        else SQLite experiment
            Note over Auth: Replay journal and compare rows
            Note over Auth: Block work on disagreement
        end
        Agent->>Tool: Present old handle
        Tool-->>Agent: Denied (0 storage reads)
    end
```

**Three rules behind the flow:**

1. **Prompt names prove nothing.** The host verifies caller identity via a trusted channel (pipe, Unix socket, or platform identity), never a name claimed by an LLM.
2. **Handles aren't bearer passwords.** An opaque task handle binds one verified agent, operation, resource, and deadline (`1–300` s locally). Copying it to another worker grants zero reads.
3. **Check twice at the tool.** Check *before* calling storage (`0` reads if cancelled), and check *again* before returning the result (so a mid-read cancellation withholds data)—independent of agent framework or cloud provider.

---

## Try it locally

### 1. Visual Playground (Node 26 + Python 3.12 on macOS/Linux)

```sh
cd examples/example-app
npm ci
npm run dev
```

If port 3100 is busy, use `PORT=3187 npm run dev` and open the same paths on port 3187.

1. Open [the local Playground](http://127.0.0.1:3100) and click **Start investigation** (launches two independent workers, **Agent A** and **Agent B**, against the same resource).
2. Approve both agents and run both checks.
3. **Revoke A**, retry both checks, and watch **A** get denied (`0` new reads) while **B** completes.
4. Click **Reapprove A** to see the same running worker resume with a fresh assignment.

Switch **Example** between **storage region review**, **release readiness**, and **order fulfillment**, then try **Live Qwen** for any of the three. Compare a 24-hour backup with a 32-hour backup, or request three units when only two are available. Watch which findings the host can verify before you publish. Only storage needs Docker for live runs. See [Walkthrough & limits](examples/example-app/README.md) and the [Playground architecture diagram](docs/playground.svg).

### 2. Compare restart behavior

The default Playground uses memory. For a separate experiment, choose **Explore SQLite recovery** from the start screen. Follow the [four recovery steps](docs/sqlite-recovery.md#run-the-playground-check). The old receipt survives a host restart. The replacement worker gets no access until the owner approves a new assignment.

### 3. Offline checks (Python 3.12 on macOS or Linux)

From the repository root, run the default memory contract first, then the full [offline suite](.github/workflows/offline.yml). The suite uses temporary SQLite files through Python’s standard library. Neither command needs Cargo, a database server, Docker or model weights.

```sh
PYTHONPATH=tests python3 -B -m unittest test_authorization.AuthorizationTests -v
python3 -m unittest discover -s tests -v
```

To read the core implementation, start with [the example approval](tests/approval.example.json), then [the tool](authorization.py) and [the acceptance tests](tests/test_authorization.py).

The host uses Python by default. With the [optional Rust binding](rust/README.md#run-the-protected-tool-with-rust), the host can select `engine="rust"` to check both invocation and release of a metadata read. The Python host still owns assignments and provider access.

Try the [broken SDK example](rust/README.md#try-the-broken-sdk) to see what a client receives when it keeps trusting a cancelled approval. The test-only control leaks a synthetic marker. The protected tool withholds it while a second worker continues reading.

---

## What cancellation changes

The [cancellation sequence and its frozen control](https://github.com/tyree88/ephemeral-agents/blob/8aef6479461aac3ecea713ef9e91f40289900b52/tests/test_authorization.py#L233-L278) use two online workers, a simulated clock and a 300-second approval for `metadata.read` on `alpha`. The trace below needs no OAuth issuer.

| Elapsed | Caller | Assignment | Decision | New provider calls |
| ---: | --- | --- | --- | ---: |
| 0 s | Worker A | 1 | Allow read and release | 1 |
| 120 s | Operator | 1 | Cancel | 0 |
| 120 s | Worker A | 1 | Deny at invocation · `cancelled` | **0** |
| 120 s | Worker B | 2 | Allow read and release | 1 |
| 120 s | Worker A | 3 | Allow read and release | 1 |

Checking only approval-time permissions makes **`1, 1, 1, 1`** calls across those four attempts. Live checks make **`1, 0, 1, 1`**. The [in-flight cancellation test](https://github.com/tyree88/ephemeral-agents/blob/8aef6479461aac3ecea713ef9e91f40289900b52/tests/test_authorization.py#L280-L304) pauses a read and verifies that the second check withholds the result. The [scope test](https://github.com/tyree88/ephemeral-agents/blob/8aef6479461aac3ecea713ef9e91f40289900b52/tests/test_authorization.py#L157-L169) verifies that substituting `beta` for `alpha` adds zero calls. Request IDs link decisions to provider calls without recording handles or payloads.

---

## Examples & labs

| Example | What it proves | Needs | Run / Guide |
| --- | --- | --- | --- |
| **Bring your own agent** | Existing worker makes `0` reads before approval and `1` filtered read after | Python 3.12 | [Contract check](docs/bring-your-own-agent.md) |
| **Delegated review** | List-only discovery proposes `alpha` & `beta`; owner approves only `alpha` for specialists | Python 3.12 (Unix) | `python3 -m examples.delegation.demo` · [Guide](examples/delegation/README.md) · [Diagram](docs/delegation.svg) · [A2A follow-up](https://github.com/tyree88/ephemeral-agents/issues/20) |
| **Model-driven delegation** | Local Qwen proposes targets; networkless specialist uses host relay before verified publish | Python 3.12, Docker, Qwen | `python3 -m examples.delegation.live --phase 3` · [Evaluation](examples/delegation/EVALUATION.md) · [Diagram](docs/model.svg) |
| **Real PostgreSQL fixture** | Restricted SQL view counts `0` lookups after cancel while peer sees updated row | Python 3.12, Docker (opt. Qwen) | `examples/postgres/run.sh` / `examples/postgres/demo.sh` · [Quickstart](examples/postgres/README.md) · [Live trace](examples/postgres/README.md#observed-live-run) · [Qwen setup](examples/postgres/README.md#run-the-agent) · [Tests](examples/postgres/test_postgres.py) · [Diagram](docs/postgres.svg) |
| **Docker container workers** | Shared authorization suite with isolated Linux workers | Python 3.12, Docker | `python3 -m unittest discover -s tests -p docker_suite.py -v` · [Suite](tests/docker_suite.py) |
| **SPIFFE/SPIRE identity lab** | Certificate renewal keeps scope (`299 s`), while replacement workers are denied (`0` reads) | Docker (Linux) | `./lab/run.sh` · [Lab guide](lab/README.md) · [Lifecycle tests](lab/spire_cases.py) |

---

## Deep dive

<details>
<summary><b>Architecture & runtime comparison (Python vs. Docker vs. SPIFFE/SPIRE)</b></summary>

All three launchers use [AuthorizationCases](https://github.com/tyree88/ephemeral-agents/blob/8aef6479461aac3ecea713ef9e91f40289900b52/tests/test_authorization.py#L16-L394), which currently defines **22 shared tests** against [the same approval](tests/approval.example.json), synthetic inventory and [policy](authorization.py). The [recorded launcher comparison](https://github.com/tyree88/ephemeral-agents/blob/db34781d4627f1368102416d7a59e3bbd08bd1fe/lab/README.md#L13-L17) covered **16 shared tests** plus launcher-specific checks. The totals below describe those runs.

![Three worker launchers use one metadata tool. SPIRE issues identities on the optional TLS path. The tool checks the host binding and the live assignment before reading storage and before returning the region.](docs/offline.svg)

| Check | Python processes | Docker containers | SPIRE lab |
| --- | --- | --- | --- |
| Historical local passes | 17 including binding | 17 including exit | 24 including TLS and lifecycle |
| Caller proof | Pipe and live child | Stream and live container ID | Mutual TLS, private socket and live child |
| B presents A's handle | Deny, zero reads | Deny, zero reads | Deny, zero reads |
| Fresh approval on fixed inventory | Only `beta` | Only `beta` | Only `beta` |
| Calls across cancellation | `1, 0, 1, 1` | `1, 0, 1, 1` | `1, 0, 1, 1` |

- **SPIFFE/SPIRE lifecycle**: Even with the same cryptographic SPIFFE ID, a replacement worker gets a fresh execution binding and is denied with zero new reads until approved. When the *original* process renews its `X.509-SVID` over mutual TLS, its active assignment keeps working at second 299 and expires at 300. The certificate clock is real while assignment time is simulated, trusting a single host, private sockets, and Unix user assignments (not cross-host identity).
- **Adding another launcher**: Reuse [AuthorizationCases](tests/test_authorization.py) with a host-side adapter like [DockerWorker](workers.py). Supply distinct instance IDs and private channels, verify channel ownership and liveness, relay requests and results, and keep runtime decisions outside the policy.

</details>

<details>
<summary><b>Threat model & trust boundaries</b></summary>

- **The tool must control the access path.** If an agent can call the backend provider directly with broader credentials, it can bypass the tool. The synthetic provider accepts reads of either bucket; in a real deployment, the tool holds that standing privilege even after an assignment expires, so compromising the tool could expose both buckets.
- **Identity assurance depends on the deployment.** A shared host identity cannot distinguish two workers on its own. The host owns the channel mapping, operator identity, permissions, and clock; a copied handle or claimed worker name cannot replace the assigned channel. The host provides no sandbox for hostile code.
- **Cancellation governs future decisions.** An operation already admitted may finish, and revocation cannot recover data already returned. The post-read release check withholds a result if the assignment closed or the recipient changed.
- **A restart ends live authority.** Memory loses retry history and audit events. The opt-in [SQLite fixture](docs/sqlite-recovery.md) retains restricted history on one trusted host. Both modes deny old handles and fail closed on verifier or authority outages. A consistent rollback can go undetected.
- **Audit records need both identities.** A provider may see only the tool's service account, so the application must connect each provider operation to the verified agent and assignment that authorized it.

</details>

<details>
<summary><b>Verification status & runtime pitfalls</b></summary>

### What has been verified

[All nine acceptance scenarios](SPEC.md#testing-decisions) run on all three local launchers. [GitHub Actions](https://github.com/tyree88/ephemeral-agents/actions/workflows/offline.yml) runs separate offline and PostgreSQL jobs. Environments remain distinct: the three-launcher comparison uses synthetic storage, the PostgreSQL CI job runs direct checks over synthetic rows, and the live model, Docker comparison, and SPIRE lab run locally.

| Progress | Work | Evidence or next decision |
| --- | --- | --- |
| 🟦 Merged | [Local authorization #42](https://github.com/tyree88/ephemeral-agents/pull/42) | Two workers, scoped reads, cancellation and result filtering |
| 🟩 Verified | [CI #15](https://github.com/tyree88/ephemeral-agents/issues/15) · [Trace #16](https://github.com/tyree88/ephemeral-agents/issues/16) | Clean checkout and the cancellation comparison above |
| 🟨 Maintainer review | [Distribution #17](https://github.com/tyree88/ephemeral-agents/issues/17) | Choose licensing terms and approve publication |
| 🟩 Verified locally | [Portability #18](https://github.com/tyree88/ephemeral-agents/issues/18) · [#19](https://github.com/tyree88/ephemeral-agents/issues/19) | Shared tests pass on process and Docker workers |
| 🟩 Verified locally | [SPIFFE/SPIRE #45–52](https://github.com/tyree88/ephemeral-agents/milestone/1) | Renewal preserves scope. Replacement needs approval. |
| 🟩 Verified locally and in CI | [PostgreSQL #54–62](https://github.com/tyree88/ephemeral-agents/milestone/2) | Direct checks in CI. Model walkthrough verified locally. |
| 🟩 Verified locally | [Dynamic delegation](https://github.com/tyree88/ephemeral-agents/milestone/3) | Dynamic workers, fixed program, independent approvals and measured PostgreSQL reads |
| 🟩 Verified locally | [Model-driven delegation](examples/delegation/EVALUATION.md) | Qwen discovery and specialist decisions, compared with fixed controls |

[GKE workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) and the [OAuth Workload Authorization Grant draft](https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02) are optional experiments. A2A (Agent-to-Agent protocol), cloud identities, and OAuth token exchange remain untested.

### Runtime pitfalls

- **A container ID alone proves too little.** The host attaches to the container it created and checks its running state on each decision, costing an extra Docker inspection per check and assuming a trusted daemon. Containers have no network or Docker socket, and this exercise leaves the policy on the same host.
- **A denial can get lost during delivery.** Stopping a container mid-read caused `BrokenPipeError` when writing a denial to its closed stream. The Docker adapter now relays only authorized results, and the [exit test](tests/docker_suite.py) checks that the host still sees the denial.
- **A mock can skip the behavior under test.** The recipient test now removes the active binding during a read so both adapters must re-verify the channel before release. Outages remain simulated.

See [PITFALLS.md](PITFALLS.md) for the full engineering failure-mode log.

</details>

<details>
<summary><b>Design influences & traceability</b></summary>

Each source links to the code, documentation, or specification that informed a design decision. Task IDs link to the planned checks in the [build plan](BUILD_PLAN.md); GKE and WAG checks belong to optional examples.

| Source | Idea we drew from it | How we plan to apply it | Checks |
| --- | --- | --- | --- |
| [Agent Principal Profiles][Agent Principal Profiles] | A specialist needs its own authorization when another agent requests work. | Check the requester against an independent approval. Return only the approved finding. | [A4](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [B4](BUILD_PLAN.md#b--dynamic-specialist-delegation) |
| [kube-agents][task credential] | A task credential is bound to a specific worker. | Reject a copied task handle when the authenticated worker differs from the assigned worker. | [A9](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [B3a](BUILD_PLAN.md#b--dynamic-specialist-delegation) |
| [AgentWrit][revocation] | A broker can revoke access at the task level. | Check live assignment state at the tool on every call. Cancel one worker while another keeps reading the same bucket. | [A7](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [A10](BUILD_PLAN.md#a--prove-the-permission-boundary-locally) |
| [Agent Substrate][Agent Substrate] | A trusted gateway can keep provider credentials outside the agent. | Keep credentials in the tool service. Verify that workers cannot access storage directly in the GKE example. | [B4](BUILD_PLAN.md#b--dynamic-specialist-delegation), [G6](BUILD_PLAN.md#g--optional-gke-deployment) |
| [Agent Credential Broker][Agent Credential Broker] | Kubernetes TokenReview provides audience and workload evidence. | In the GKE example, require a verified pod UID and match it to the Job and assignment. | [G4](BUILD_PLAN.md#g--optional-gke-deployment) |
| [Claude Managed Agents][Claude Managed Agents] | An agent identity can span multiple sessions. | Test assignment cancellation independently of token expiry in the optional grant flow. | [C5](BUILD_PLAN.md#c--optional-wag-experiment), [C6](BUILD_PLAN.md#c--optional-wag-experiment) |
| [OAuth WAG draft 02][WAG draft 02] | A workload can request access under its own identity. | In the optional exchange, distinguish the signed grant from the API access token. Reject both paths after cancellation. | [C2](BUILD_PLAN.md#c--optional-wag-experiment), [C5](BUILD_PLAN.md#c--optional-wag-experiment) |

</details>

[Agent Principal Profiles]: https://github.com/mcguinness/agent-principal-profiles/blob/dd2124ca5acc0d708003cfc95ff6de4bb518c619/README.md#L158-L165
[task credential]: https://github.com/gke-labs/kube-agents/blob/ec96d6ecb42ceb25bde63f2f4d7f646c311d884d/a2a/taskcred/taskcred.go#L1-L24
[revocation]: https://github.com/devonartis/agentwrit/blob/3c187b8af72e5f3364ac797a9d6250986d64e70d/internal/revoke/rev_svc.go#L73-L107
[Agent Substrate]: https://github.com/agent-substrate/substrate/blob/a66c590e791500a53b75031de37f980a32facd50/docs/guides/egress-credential-injection.md#L169-L187
[Agent Credential Broker]: https://github.com/amorabito/agent-cred-broker/blob/3e1903d9b3cd8daeb0d9db51d12a36d7d0deaa02/internal/authn/tokenreview.go#L145-L173
[Claude Managed Agents]: https://platform.claude.com/docs/en/managed-agents/workload-authorization-grants
[WAG draft 02]: https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02#section-4
