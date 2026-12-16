# Ephemeral Agents · Implementation plan

**First release:** an existing agent can lose access to one assignment while its session, other assignments and independently approved peers continue working.

[Product requirements](PRD.md) · [Architecture](ARD.md) · [Issue-ready spec](SPEC.md) · [Acceptance tests](SPEC.md#testing-decisions)

## Delivery order

1. **First change.** A1, P1 and A2–A6. Demonstrate one authorized read and one denied target with provider call counts. Use fixture identities only. This is a development slice, not a security demonstration.
2. **Local release.** A7–A12 and P2–P3. Exercise the protected tool directly using independently authenticated clients. Require T1–T9 before marking the release complete. P4 governs public distribution.
3. **Portability.** R1–R2. Reuse the suite with another identity source and launcher. Report only environments exercised.
4. **Optional examples.** B covers A2A commissioning, C covers a draft-based token exchange and G covers GKE. Pick each independently. No example gates the local release.

## Task map

Use the [parent issue](https://github.com/tyree88/ephemeral-agents/issues/1) for live status. Check a row only after the pass condition is observed. Attach the command, revision and redacted result to the change review. If a dependency changes, rerun its affected scenarios. Keep provider credentials out of the worker. See the architecture document for trust and timing assumptions.

### A · Prove the permission boundary locally

| Done | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [ ] | A1 | — | Define an offline scenario with an owner, two workers, a clock and an observable provider. | The scenario starts without an agent framework, network account or live model. |
| [ ] | A2 | A1 | Give the synthetic provider alpha and beta metadata and a private sentinel field. | Provider fixtures can return either bucket. The tool must enforce scope. |
| [ ] | A3 | A2 | Define a bounded request with worker, action, canonical resource, recipient, duration and request key. | Reject wildcards, unknown fields, unsupported operations and invalid durations. |
| [ ] | A4 | A3 | Verify the approving owner and allowed assignment scope. | Reject unauthorized approvals and mismatched owner scope. T1. |
| [ ] | A5 | A4 | Issue a handle per assignment with owner-scoped idempotency and a server deadline. | Duplicate approval returns the same assignment. Changed inputs conflict. T1. |
| [ ] | A6 | A5 | Expose one protected metadata operation with validated target and filtered result. | T2. The approved read adds one provider call. Denials add zero. |
| [ ] | A7 | A6 | Serialize authorized closure and live checks. Enforce expiry, terminal state and outage behavior. | T5–T6. No stale approval after recovery or restart. |
| [ ] | A8 | A7 | Emit redacted structured decision events. | One trace reconstructs caller, task, agent, action, resource, result and reason. A sentinel token never appears. |
| [ ] | A9 | A8 | Replace fixture identities in acceptance tests with two local processes bound to separate trusted channels. | T3. Reject missing identity, invented IDs and a copied handle. |
| [ ] | A10 | A9 | Cancel one assignment while both clients and their original sessions remain live. | T4. Preserve both a peer on the same resource and another assignment for the same agent. |
| [ ] | A11 | A10 | Recheck assignment and recipient before releasing a result. Correlate decision and provider evidence. | T7–T8. Suppress late and unauthorized results. Verify redaction. |
| [ ] | A12 | A11 | Compare live decisions to a test-only snapshot with identical inputs and timing. | T9. Only the stale read changes from allowed to denied. |

**Checkpoint A.** Require T1–T9 to pass at the protected tool. Keep the snapshot comparator out of deployable code.

### P · Make the project reproducible for a public reader

| Done | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [ ] | P1 | A1 | Add ignore rules and synthetic sample configuration before the first implementation commit. | Local keys, tokens, cloud state, private traces and kubeconfigs are excluded. Scan staged files and history before publication. |
| [ ] | P2 | A12, P1 | Document the offline command and run it in credential-free CI. | T1–T9 pass from a clean checkout without provider SDKs or a container engine. |
| [ ] | P3 | P2 | Document the architecture, trust boundaries, threat model and a redacted trace in the README. | A reader can identify the standing privilege, what expires, who enforces resource scope and which tests ran live. |
| [ ] | P4 | P3 | Review licensing, third-party assets, history and cloud instructions. | No private interview notes, employer details, real inventory or secrets. Publish only after explicit approval. |

### R · Prove portability

| Done | ID | Depends | Change | Pass condition |
|---|---|---|---|
| [ ] | R1 | P2 | Package the same behavioral tests for any launcher and identity verifier. | Run locally without cloud, container or provider SDK dependencies. Change the approval with inventory fixed and verify a different fresh assignment. |
| [ ] | R2 | R1 | Select a second runtime with independent worker proof. A container runtime or G5 can supply this target. | Run the same suite and fixture on both. Compare decisions, caller binding and provider call counts with no platform branches in policy. Publish coverage only for targets tested. |

### B · Create specialists dynamically over A2A

| Done | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [ ] | B1 | P2 | Register a storage-review skill on a stable A2A service using the selected SDK. Verify the existing client contract or supply a minimal client. | A real client discovers the skill and submits a task. Reject unauthenticated callers and requests without independent owner approval. |
| [ ] | B2 | B1, A5 | Connect discovery output to a structured proposal. | An empty environment creates zero tasks. An approved bucket creates one. A bucket name cannot introduce instructions. |
| [ ] | B3 | B2, A8 | Launch one local worker process per approved task from a fixed entry point. | Two independent requests produce different agent IDs. A duplicate starts no extra process. |
| [ ] | B3a | B3 | Bind each trusted launcher channel to one instance and one assignment. | Reject a swapped handle, invented worker ID and reused bootstrap proof. |
| [ ] | B4 | B3a | Give the worker only the assigned tool and return a typed assessment artifact. | The authorized recipient gets only the approved finding, never raw metadata. No credentials appear in messages, artifacts or model inputs. |
| [ ] | B5 | B4 | Wire A2A cancellation into task state before stopping the worker. | A cancelled task cannot publish a late success. A second cancellation is safe. |
| [ ] | B6 | B5 | Hold two workers open before delivery. Cancel A, then retry before expiry. | A fails before provider access and cannot publish. B succeeds even on the same bucket. Repeat with different buckets, an outage and a swapped handle. |

**Checkpoint B.** Run one real A2A exchange and capture its sanitized trace. Label deterministic planner replays and live model runs separately.


### C · Optional WAG experiment

| Done | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [ ] | C1 | P2 | Bind each grant request to one verified worker and one active assignment. Use a local test identity provider first. | A worker cannot choose its own subject or claim another task. A second worker cannot claim the same slot. |
| [ ] | C2 | C1 | Implement a lab issuer using a maintained JOSE library and generated local keys. Pin WAG draft 02. | The signed assertion uses oauth-wag+jwt, trusted issuer, unique subject, authorization-server audience, expiry, issued-at and unique grant ID. |
| [ ] | C3 | C2 | Validate the JWT bearer grant with pinned issuer keys, algorithm, audience, lifetime and replay tracking. | Wrong issuer, type, audience, expiry and reused grant ID are rejected. Keys are never accepted from assertion-supplied URLs. |
| [ ] | C4 | C3 | Issue an opaque access token bound to agent, assignment, tool API, allowed scope and deadline. | Scope expansion fails. Token expires by the earliest applicable deadline. No refresh token is issued. |
| [ ] | C5 | C4, A7 | Validate token, worker proof and live assignment. Reject a valid unused assertion presented after cancellation. | A valid token reads only alpha. A grant assertion cannot be used as an API token. Cancellation blocks both a fresh grant and reuse of a live token. |
| [ ] | C6 | C5, A10 | Run two specialists concurrently against separate authorized test tasks. | Each can only use its assigned resource. Cancelling one leaves the other working. |

**Checkpoint C.** This is a draft-based interoperability experiment with test workload proof. Do not label it a certified implementation. Keep test issuers out of deployed builds.

### G · Optional GKE deployment

| Done | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [ ] | G0 | R1 | Write a deployment plan with project, region, estimated spend, time limit and explicit teardown inventory. | Review the plan before provisioning. Fixtures remain the default. |
| [ ] | G1 | G0 | After cost approval, create a disposable GKE Autopilot environment and dedicated worker namespace. | Workload Identity Federation is enabled. No downloaded Google service-account keys exist. |
| [ ] | G2 | G1 | Create the worker service account and restrict the launcher to approved Job shapes using RBAC plus admission policy. | A different service account, image, privileged pod or unapproved volume is rejected. Worker cannot create Jobs or read Secrets. |
| [ ] | G3 | G2 | Launch a pinned worker image as a Job with a projected tool-audience token, bounded runtime, no automatic retry and cleanup TTL. | Observe the Job UID and pod UID. A timed-out Job is cleaned up. No default API token is mounted. |
| [ ] | G4 | G3, A9 | Replace local proof with Kubernetes TokenReview and match the verified pod UID to its trusted Job owner UID and assignment. | Two pods sharing a service account get distinct subjects. A mismatched pod, wrong audience or deleted pod fails verification. |
| [ ] | G5 | G4, R1 | Use pod proof plus the task handle over TLS. Repeat the R1 suite. | Verify the real pod on every call. Missing pod UID fails closed. No WAG dependency. |
| [ ] | G6 | G5 | Bind only the tool API's Google principal to minimal metadata access on a disposable bucket. | The API reads approved metadata. The worker has no direct bucket access. Neither can read objects or write data. |
| [ ] | G7 | G6 | Commit cancellation, retry with the worker alive, then terminate the Job. | The next API call fails before token expiry. Measure any in-flight work separately. Verify no replacement worker starts. |
| [ ] | G8 | G7 | Tear down only resources created by this run. | Verify the cluster, bucket, temporary IAM bindings and any billable build artifacts are gone. Retain only redacted evidence. |

## References

- [A2A specification](https://a2a-protocol.org/latest/specification/) for task and artifact semantics.
- [WAG draft 02](https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02) for the self-acting workload grant.
- [GKE Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) for Google resource access.
- [Bound Kubernetes service-account tokens](https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/) for pod identity and TokenReview.
- [Kubernetes Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/) for execution, timeouts and cleanup.
