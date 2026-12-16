# Ephemeral Agents

**Task-scoped authorization for AI agents.** Give an existing agent access to a specific resource for one task. Revoke that access while the agent keeps running.

Your application chooses how to build, run and coordinate agents. Ephemeral Agents verifies who is calling and decides whether the requested action is still authorized. The tool that controls access to the resource enforces that decision.

**Local reference implementation.** [Product requirements](PRD.md) · [Architecture](ARD.md) · [Implementation spec](SPEC.md) · [Build plan](BUILD_PLAN.md).

## Why this exists

A storage agent runs all day. At 9:00, an operator gives it five minutes to review the configuration of bucket `alpha`. At 9:02, the operator cancels the review. The agent still has an authenticated session, and its access token is valid until 9:05.

**What happens if it tries to read `alpha` again at 9:03?**

A tool that checks only the token signature and expiry could still allow the read. A tool that checks the current assignment can deny it immediately after cancellation is confirmed. Another agent with its own approval for the same bucket can keep working.

The agent can stay online for days while each assignment grants access for minutes.

## Try the Ephemeral Agents Playground

From `examples/example-app`, run `npm ci` and `npm run dev` with Node 26 and Python 3.12 on macOS or Linux. Open [the local Playground](http://127.0.0.1:3100). Choose **Start investigation**, approve both specialists and run both checks. Revoke A, retry and inspect each agent. A remains verified but loses access. B returns a finding. Approve A again to see the same worker resume.

![A local owner approves two independent Node workers. The Python host verifies the peer and the tool checks each read before release. The live map receives redacted observations.](docs/playground.svg)

Use **Example** to switch between storage region review, release readiness and order fulfillment. Try revoking the stock agent while the pickup agent continues. The two new examples use guided workers and in-memory data.

The diagram shows the Docker PostgreSQL option for storage review. Guided mode starts with synthetic in-memory storage and real worker processes. Choose **Live Qwen** to have a local model propose the investigation, select the tool and assess released evidence. [Walkthrough, developer checks and limits](examples/example-app/README.md).

## Bring your own agent

[Run the integration contract check](docs/bring-your-own-agent.md) with an already running worker. Verify zero provider reads before approval and one filtered read afterward. The check uses a local test process and synthetic storage.

## Delegate a review without giving discovery read access

Run `python3 -m examples.delegation.demo` from the repository root on Unix with Python 3.12. A list-only agent proposes two resources. The owner rejects beta and approves two independent reviews of alpha. Cancel A while both processes are running. A makes **zero reads**. B makes **one read** and returns a boolean to the designated reviewer.

![Discovery proposes work. An owner approves a single worker. The host checks the live assignment before reading, releasing the region and publishing the finding.](docs/delegation.svg)

Red marks the owner decision and live assignment. Green shows how the host relays requests between the specialist and protected tool. Only the tool reads the purple data source. A cancellation can still stop publication after the worker has computed its finding.

[Run the example and inspect the negative controls](examples/delegation/README.md) · [Optional A2A follow-up](https://github.com/tyree88/ephemeral-agents/issues/20)

## Run model-driven discovery and delegation

[Set up local Qwen](examples/delegation/EVALUATION.md) and run `python3 -m examples.delegation.live --phase 3`. Discovery votes on which synthetic resources need review. A scripted owner independently approves alpha and denies beta. A fresh specialist chooses a tool and classifies the observed region. The host checks the claim against that lookup before publication.

![An approved networkless specialist uses a trusted relay to reach local Qwen. Only the protected tool reads PostgreSQL. The host publishes a verified finding after completion.](docs/model.svg)

Red marks access decisions. Both green model roles use one local server with separate messages. The specialist has no network route. Cancelling during the final model request can still prevent delivery to the reviewer.

## Try it with a real agent and PostgreSQL

[Developer quickstart](examples/postgres/README.md) · [Live model trace](examples/postgres/README.md#observed-live-run) · [Integration tests](examples/postgres/test_postgres.py)

With Python 3.12 and Docker running Linux containers, run the direct checks from the repository root. They start a private PostgreSQL fixture, test access from isolated workers and remove the fixture.

```sh
examples/postgres/run.sh
```

For the live walkthrough, [set up llama-server and Qwen](examples/postgres/README.md#run-the-agent), then run `examples/postgres/demo.sh`. Approve a read, change the row and cancel access. Watch PostgreSQL count zero new lookups for the cancelled worker while its peer still sees the updated region.

![A networkless worker uses the host relay for local inference. The tool verifies the worker and assignment, reads through a restricted PostgreSQL view and checks again before releasing the region.](docs/postgres.svg)

**Follow the green path.** The model chooses a resource. The trusted host supplies the handle and operation. The tool checks the live assignment before the query and again before releasing the region. Only the reader connects to PostgreSQL for lookups. The operator separately seeds, updates and measures the fixture.

## Run the offline check

With Python 3.12, run the same command as [CI](.github/workflows/offline.yml) from the repository root.

```sh
python3 -m unittest discover -s tests -v
```

The tests start two local processes, use a simulated clock and count calls to a synthetic storage provider. They need no network, cloud account, container engine, model or installed dependencies. The trusted host binds each worker to its own private channel. The owner and permissions are fixtures.

Start with [the example approval](tests/approval.example.json), then follow [the tool](authorization.py) and [the acceptance tests](tests/test_authorization.py). The local tool only returns the region to the assigned worker. It accepts lowercase identifiers and integer durations from 1 to 300 seconds.

## What cancellation changes

This redacted trace comes from [the cancellation test](tests/test_authorization.py#L179-L225). Both workers stay online. The operator approves three assignments for `metadata.read` on `alpha` at time zero. Each lasts up to 300 seconds. The local example uses opaque handles and a simulated clock. It needs no OAuth issuer.

| Elapsed | Caller | Assignment | Decision | New provider calls |
| ---: | --- | --- | --- | ---: |
| 0 s | Worker A | 1 | Allow read and release | 1 |
| 120 s | Operator | 1 | Cancel | 0 |
| 120 s | Worker A | 1 | Deny at invocation · `cancelled` | **0** |
| 120 s | Worker B | 2 | Allow read and release | 1 |
| 120 s | Worker A | 3 | Allow read and release | 1 |

The table replaces random audit references with numbers and groups invocation and release by request ID. The same ID connects a decision to the provider call. Handles, raw messages and provider payloads stay out of the audit log.

**Why check twice?** Cancellation before admission stops the call. Cancellation during a read can still prevent delivery. The [in-flight test](tests/test_authorization.py#L226-L251) pauses the provider, cancels the assignment and verifies that one call occurred and no result escaped.

With the test-only snapshot of permissions at approval time, the four reads make `1, 1, 1, 1` calls. Checking current state changes that to `1, 0, 1, 1`. The [scope test](tests/test_authorization.py#L105-L117) separately verifies that substituting `beta` for `alpha` adds zero calls.

## How the local tool works

![Three worker launchers use one metadata tool. SPIRE issues identities on the optional TLS path. The tool checks the host binding and the live assignment before reading storage and before returning the region.](docs/offline.svg)

The **amber** SPIRE path adds mutual TLS. All paths reach the **green** tool, which checks the **blue** host binding and **red** assignment authority twice, before reading and before releasing the region. The host owns the worker alias. The owner approves its scope.

### Optional SPIFFE/SPIRE lab

With Docker running Linux containers, run `./lab/run.sh` from the repository root. Allow time for image downloads, registration and real certificate rotation. See the [lab guide](lab/README.md) for setup, privileges and teardown.

**Can a replacement use a previous worker’s approval?** The lab gives it the same SPIFFE ID and a fresh execution binding. The old handle is denied with zero new provider calls. A new approval succeeds. When the original process instead renews its X.509-SVID and reconnects, its active assignment still works at second 299 and expires at 300. Cancelled access stays closed. [Lifecycle tests](lab/spire_cases.py)

The certificate clock is real. Assignment time is simulated. The lab trusts a single host, its private sockets and Unix user assignments. It does not demonstrate remote process identity across hosts.

### Repeat the checks with Docker

Use Python 3.12 on a Unix host with a running Docker engine configured for Linux containers. Docker may download the pinned BusyBox image on first use. From the repository root, run

```sh
python3 -m unittest discover -s tests -p docker_suite.py -v
```

All three launchers run **16 shared tests** against [the same approval](tests/approval.example.json), synthetic inventory and [policy](authorization.py). The host runs the tool and the workers relay test messages.

| Check | Python processes | Docker containers | SPIRE lab |
| --- | --- | --- | --- |
| Tests passed locally | 17 including binding | 17 including exit | 24 including TLS and lifecycle |
| Caller proof | Pipe and live child | Stream and live container ID | Mutual TLS, private socket and live child |
| B presents A’s handle | Deny, zero reads | Deny, zero reads | Deny, zero reads |
| Fresh approval on fixed inventory | Only beta | Only beta | Only beta |
| Calls across cancellation | `1, 0, 1, 1` | `1, 0, 1, 1` | `1, 0, 1, 1` |

To try another launcher, reuse [AuthorizationCases](tests/test_authorization.py) with a host-side adapter like [DockerWorker](workers.py). Supply distinct instance IDs and private channels, verify channel ownership and liveness, relay requests and results, and clean up the pair. Keep runtime decisions outside the policy.

### Pitfalls across runtimes

- **A container ID alone proves too little.** The host attaches to the container it created and checks its running state on each decision. This costs an extra Docker inspection per check and assumes a trusted daemon. The containers have no network or Docker socket. This exercise leaves the policy on the same host.
- **A denial can get lost during delivery.** When we stopped a container mid-read, sending a denial down its closed stream raised `BrokenPipeError`. The Docker adapter now relays only authorized results. The [exit test](tests/docker_suite.py) checks that the host still sees the denial.
- **A mock can skip the behavior under test.** The recipient test now removes the active binding during a read. Both adapters have to verify the channel again before release. Outages remain simulated.

### Integrating an existing agent

1. **Establish identity.** Configure a trusted way to verify the caller. A local launcher might bind a private channel to a worker process. A hosted service might validate a platform-issued identity. An agent name supplied in a prompt proves nothing.
2. **Approve an assignment.** A trusted owner specifies the agent, operation, resource, expiration and who may receive the result. The agent gets an opaque handle that refers to this assignment. Possession of the handle alone grants no access.
3. **Check each operation.** The protected tool supplies the verified caller, task handle, actual operation and resource to the service. If the assignment is inactive, the caller doesn't match or the tool cannot obtain a current decision, the tool denies the request.
4. **End access.** Completion, cancellation or expiry closes the assignment. Check again before releasing a result. Record the decision and reason without logging credentials, prompts or resource contents.

The agent can be a long-running assistant, a queue worker or a specialist created on demand. The integration point is the tool or API that performs the action. A framework, messaging protocol or cloud provider should be replaceable without changing the authorization rules.

## Threat model and trust boundaries

- **The tool must control the access path.** If an agent can call the provider directly with broader credentials, it can bypass the tool. The synthetic provider accepts reads of either bucket. In a deployment the tool would retain that standing privilege even after an assignment expired. Compromising the tool could expose both buckets.
- **Identity assurance depends on the deployment.** A shared host identity cannot distinguish two workers by itself. The host owns the channel mapping, operator identity, permissions and clock. A copied handle or a claimed worker name cannot replace the assigned channel. The host provides no sandbox for hostile code.
- **Cancellation governs future decisions.** An operation already admitted may finish. Revocation cannot recover data already returned. The release check withholds a result if the assignment has closed or the recipient has changed.
- **State lives in memory.** A verifier or authority outage denies access. Restarting the authority invalidates all handles and loses retry history and audit events.
- **Audit records need both identities.** A provider may see only the tool's account. The application must connect each provider operation to the verified agent and assignment that authorized it.

## What has been verified

[All nine acceptance scenarios](SPEC.md#testing-decisions) run on all three launchers. [GitHub Actions](https://github.com/tyree88/ephemeral-agents/actions/workflows/offline.yml) runs separate offline and PostgreSQL jobs. The three-launcher comparison uses synthetic storage. The PostgreSQL example uses real database queries over synthetic rows. The live model, Docker comparison and SPIRE lab run locally.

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

[GKE workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) and the [OAuth Workload Authorization Grant draft](https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02) are optional experiments. A2A, cloud identities and OAuth token exchange remain untested.

## Design influences and traceability

Each source links to the code, documentation or specification that informed a design decision. The task IDs link to the planned checks in the [build plan](BUILD_PLAN.md). The build plan links each check to its implementation status. The GKE and WAG checks belong to optional examples.

| Source | Idea we drew from it | How we plan to apply it | Checks |
| --- | --- | --- | --- |
| [Agent Principal Profiles][Agent Principal Profiles] | A specialist needs its own authorization when another agent requests work. | Check the requester against an independent approval. Return only the approved finding. | [A4](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [B4](BUILD_PLAN.md#b--dynamic-specialist-delegation) |
| [kube-agents][task credential] | A task credential is bound to a specific worker. | Reject a copied task handle when the authenticated worker differs from the assigned worker. | [A9](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [B3a](BUILD_PLAN.md#b--dynamic-specialist-delegation) |
| [AgentWrit][revocation] | A broker can revoke access at the task level. | Check live assignment state at the tool on every call. Cancel one worker while another keeps reading the same bucket. | [A7](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [A10](BUILD_PLAN.md#a--prove-the-permission-boundary-locally) |
| [Agent Substrate][Agent Substrate] | A trusted gateway can keep provider credentials outside the agent. | Keep credentials in the tool service. Verify that workers cannot access storage directly in the GKE example. | [B4](BUILD_PLAN.md#b--dynamic-specialist-delegation), [G6](BUILD_PLAN.md#g--optional-gke-deployment) |
| [Agent Credential Broker][Agent Credential Broker] | Kubernetes TokenReview provides audience and workload evidence. | In the GKE example, require a verified pod UID and match it to the Job and assignment. | [G4](BUILD_PLAN.md#g--optional-gke-deployment) |
| [Claude Managed Agents][Claude Managed Agents] | An agent identity can span multiple sessions. | Test assignment cancellation independently of token expiry in the optional grant flow. | [C5](BUILD_PLAN.md#c--optional-wag-experiment), [C6](BUILD_PLAN.md#c--optional-wag-experiment) |
| [OAuth WAG draft 02][WAG draft 02] | A workload can request access under its own identity. | In the optional exchange, distinguish the signed grant from the API access token. Reject both paths after cancellation. | [C2](BUILD_PLAN.md#c--optional-wag-experiment), [C5](BUILD_PLAN.md#c--optional-wag-experiment) |

[Agent Principal Profiles]: https://github.com/mcguinness/agent-principal-profiles/blob/dd2124ca5acc0d708003cfc95ff6de4bb518c619/README.md#L158-L165
[task credential]: https://github.com/gke-labs/kube-agents/blob/ec96d6ecb42ceb25bde63f2f4d7f646c311d884d/a2a/taskcred/taskcred.go#L1-L24
[revocation]: https://github.com/devonartis/agentwrit/blob/3c187b8af72e5f3364ac797a9d6250986d64e70d/internal/revoke/rev_svc.go#L73-L107
[Agent Substrate]: https://github.com/agent-substrate/substrate/blob/a66c590e791500a53b75031de37f980a32facd50/docs/guides/egress-credential-injection.md#L169-L187
[Agent Credential Broker]: https://github.com/amorabito/agent-cred-broker/blob/3e1903d9b3cd8daeb0d9db51d12a36d7d0deaa02/internal/authn/tokenreview.go#L145-L173
[Claude Managed Agents]: https://platform.claude.com/docs/en/managed-agents/workload-authorization-grants
[WAG draft 02]: https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02#section-4
