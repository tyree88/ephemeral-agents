# Ephemeral Agents

**An identity and authorization service for AI agents.** Give an existing agent access to a specific resource for one task. Revoke that access while the agent keeps running.

Your application chooses how to build, run and coordinate agents. Ephemeral Agents verifies who is calling and decides whether the requested action is still authorized. The tool that controls access to the resource enforces that decision.

**Local reference implementation.** [Product requirements](PRD.md) · [Architecture](ARD.md) · [Implementation spec](SPEC.md) · [Build plan](BUILD_PLAN.md).

## Why this exists

A storage agent runs all day. At 9:00, an operator gives it five minutes to review the configuration of bucket `alpha`. At 9:02, the operator cancels the review. The agent still has an authenticated session, and its access token is valid until 9:05.

**What happens if it tries to read `alpha` again at 9:03?**

A tool that checks only the token signature and expiry could still allow the read. A tool that checks the current assignment can deny it immediately after cancellation is confirmed. Another agent with its own approval for the same bucket can keep working.

The agent can stay online for days while each assignment grants access for minutes.

## Run the offline check

With Python 3.12, run the same command as [CI](.github/workflows/offline.yml) from the repository root.

```sh
python3 -m unittest discover -s tests -v
```

The tests start two local processes, use a simulated clock and count calls to a synthetic storage provider. They need no network, cloud account, container engine, model or installed dependencies. The trusted host binds each worker to its own private channel. The owner and permissions are fixtures.

Start with [the example approval](tests/approval.example.json), then follow [the tool](authorization.py) and [the acceptance tests](tests/test_authorization.py). The local tool only returns the region to the assigned worker. It accepts lowercase identifiers and integer durations from 1 to 300 seconds.

## What the tool should see

The test suite sends requests directly to the tool, bypassing the model. Both agents stay online. Agent A keeps the same authenticated session and task handle throughout. The offline example needs no OAuth issuer.

| Time | Request | Expected decision | Storage API calls |
| --- | --- | --- | ---: |
| 09:00 | Agent A reads metadata for `alpha` | Allow | 1 |
| 09:01 | Agent A reads metadata for `beta` | Deny · outside assignment | 0 |
| 09:02 | Operator cancels A's assignment | Cancellation committed | 0 |
| 09:03 | Agent A retries `alpha` | Deny · cancelled | 0 |
| 09:03 | Agent B reads `alpha` under its own assignment | Allow | 1 |

The last two calls distinguish revoking one assignment from blocking the whole bucket. Counting calls to the storage API verifies that a denial stops the read before it reaches the provider.

## Where it fits

```mermaid
flowchart LR
    Owner[Task owner] -->|Approve or cancel| Auth[Ephemeral Agents]
    Agent[Existing agent] -->|Request an action| Tool[Protected tool or API]
    Tool -->|Verified caller, task, action, resource| Auth
    Auth -->|Allow or deny| Tool
    Tool -->|Only if allowed| Resource[Protected resource]
    Auth -->|Record decision| Audit[Audit log]
```

### Integrating an existing agent

1. **Establish identity.** Configure a trusted way to verify the caller. A local launcher might bind a private channel to a worker process. A hosted service might validate a platform-issued identity. An agent name supplied in a prompt proves nothing.
2. **Approve an assignment.** A trusted owner specifies the agent, operation, resource, expiration and who may receive the result. The agent gets an opaque handle that refers to this assignment. Possession of the handle alone grants no access.
3. **Check each operation.** The protected tool supplies the verified caller, task handle, actual operation and resource to the service. If the assignment is inactive, the caller doesn't match or the tool cannot obtain a current decision, the tool denies the request.
4. **End access.** Completion, cancellation or expiry closes the assignment. Check again before releasing a result. Record the decision and reason without logging credentials, prompts or resource contents.

The agent can be a long-running assistant, a queue worker or a specialist created on demand. The integration point is the tool or API that performs the action. A framework, messaging protocol or cloud provider should be replaceable without changing the authorization rules.

<details>
<summary>What if one agent commissions another?</summary>

A discovery agent can list buckets. It has permission to request an assessment, but it cannot inspect bucket configuration itself.

An assessment owner separately approves a specialist to read metadata for `alpha`. The application's orchestrator launches the specialist. Ephemeral Agents verifies the specialist's identity and binds it to the approved assignment. The discovery agent receives only the permitted finding.

The specialist's authority comes from the assessment owner. The parent cannot grant itself more permissions by creating a child, and it never receives the child's credentials.

The [A2A example in the build plan](BUILD_PLAN.md#b--create-specialists-dynamically-over-a2a) explores this case. A single existing agent could use the same authorization model without an orchestrator.

</details>

## Security boundaries

- **The tool must control the access path.** If an agent can call the provider directly with broader credentials, it can bypass the tool. In the reference design, only the tool holds provider credentials. Its privileges remain a risk.
- **Identity assurance depends on the deployment.** A shared host identity cannot distinguish two workers by itself. The local design assumes a trusted launcher and host. It does not sandbox hostile code.
- **Cancellation governs future decisions.** An operation already admitted may finish. Revocation cannot recover data already returned. A result check can prevent a late response from being delivered.
- **Audit records need both identities.** A provider may see only the tool's account. The application must connect each provider operation to the verified agent and assignment that authorized it.

## Roadmap

Follow the [implementation tracker](https://github.com/tyree88/ephemeral-agents/issues/1) for dependencies and open tasks.

The offline comparison runs the same requests twice. After cancellation the test-only snapshot still permits the read. The live check prevents it. An independent assignment for the same worker and a peer on the same bucket both remain usable.

| Milestone | Evidence required |
| --- | --- |
| Local policy | Reproduce the table above without a cloud account, containers or a live model. |
| Worker isolation | Show that B cannot use A's handle with B's own identity. |
| Optional A2A example | Commission a fresh specialist and return only an approved finding. |
| Portability | Run the same checks on a second runtime without adding platform-specific policy branches. |

[GKE workload identity](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) and the [OAuth Workload Authorization Grant draft](https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02) are optional experiments. No framework, protocol or deployment integration has been verified yet.

## Design influences and traceability

Each source links to the code, documentation or specification that informed a design decision. The task IDs link to the planned checks in the [build plan](BUILD_PLAN.md). The build plan links each check to its implementation status. The GKE and WAG checks belong to optional examples.

| Source | Idea we drew from it | How we plan to apply it | Checks |
| --- | --- | --- | --- |
| [Agent Principal Profiles][Agent Principal Profiles] | A specialist needs its own authorization when another agent requests work. | Check the requester against an independent approval. Return only the approved finding. | [A4](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [B4](BUILD_PLAN.md#b--create-specialists-dynamically-over-a2a) |
| [kube-agents][task credential] | A task credential is bound to a specific worker. | Reject a copied task handle when the authenticated worker differs from the assigned worker. | [A9](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [B3a](BUILD_PLAN.md#b--create-specialists-dynamically-over-a2a) |
| [AgentWrit][revocation] | A broker can revoke access at the task level. | Check live assignment state at the tool on every call. Cancel one worker while another keeps reading the same bucket. | [A7](BUILD_PLAN.md#a--prove-the-permission-boundary-locally), [A10](BUILD_PLAN.md#a--prove-the-permission-boundary-locally) |
| [Agent Substrate][Agent Substrate] | A trusted gateway can keep provider credentials outside the agent. | Keep credentials in the tool service. Verify that workers cannot access storage directly in the GKE example. | [B4](BUILD_PLAN.md#b--create-specialists-dynamically-over-a2a), [G6](BUILD_PLAN.md#g--optional-gke-deployment) |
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
