# Architecture requirements · Ephemeral Agents

**Design decision.** Keep one portable authorization core behind a protected tool. Start in a single trusted host with two real client processes and an in-memory authority. A service boundary does not require multiple deployed services.

## Vocabulary

| Term | Definition |
|---|---|
| Principal | An identity established by a trusted verifier, scoped to its issuer. |
| Worker | A particular authenticated executing instance. An agent name alone cannot distinguish instances. |
| Owner | The principal allowed to approve and revoke an assignment under the host's policy. |
| Assignment | An immutable permission for a worker to perform one operation on one canonical resource until a deadline, with a named result recipient. Its lifecycle state may change. |
| Handle | An opaque reference to one assignment. It cannot establish caller identity. |
| Protected tool | The enforcement point that controls provider access and result release. |
| Provider | The system holding the resource. The local provider is synthetic and counts method calls. |

## Contract at the trust boundary

| Operation | Trusted inputs and checks | Observable outcome |
|---|---|---|
| Approve | Verify owner and policy. Bind owner, worker, operation, canonical resource, recipient, deadline and request key. | Create one active assignment. Repeat identical owner-scoped requests idempotently. Return a conflict on changed inputs. Never reactivate a terminal assignment. |
| Invoke | Resolve the caller independently from the channel. Derive the action from the tool method and the resource from the validated arguments actually used. Match the complete tuple to current state. | Execute only the checked operation against that exact resource. Denial makes zero provider calls. |
| Release | Verify the intended recipient, worker binding, live state and deadline again. Filter to permitted fields. | Return an approved finding or withhold it. No raw provider payload crosses the boundary. |
| Cancel or complete | Authenticate the owner for closure. Serialize changes with decisions. Repeated close requests return the recorded terminal outcome. | Acknowledge only after commit. Unauthorized callers cannot change state. |

The authority delivers a handle to the assigned worker through a trusted channel. A commissioning flow must keep the handle away from the requester. A caller may operate multiple assignments. Each request names exactly one and never combines privileges across them.

## Lifecycle and timing

- Approval creates an active assignment. Cancellation, completion or reaching the deadline ends authority. The first terminal transition wins. At exactly the deadline, deny. Server time controls the comparison.
- Serialize the final admission check and state changes at the decision service. Every invocation gets an independent decision. Never cache an allow across calls. A cancellation acknowledgement guarantees that subsequent decisions see the updated state.
- An operation admitted earlier may finish. Recheck before releasing its result. Already released data cannot be recalled. If release was authorized before cancellation, delivery may still finish. Do not promise atomic cancellation of external effects.
- Unknown identity, ambiguous resource, missing assignment, verifier error or unavailable state denies the operation. An outage is not a terminal transition. Recovery must preserve prior cancellations. A local authority restart invalidates all outstanding handles. Reapproval requires a fresh handle.
- External denial should reveal no other worker's assignment details. Restricted audit events include request ID, non-secret assignment reference, principal, operation, resource alias, decision, reason, timestamp and provider correlation ID when admitted. Never record usable handles or tokens.

## Local implementation choices

Use Python's standard library for the first local slice unless an existing project constraint emerges. A trusted parent owns state and gives each child an independent private communication channel. The parent binds each channel to the worker it started and derives the principal from that channel. Client-supplied identity fields have no authority. Keep simulated owners and clock controls outside the worker interface. Run the local suite with `python3 -m unittest discover -s tests`.

The synthetic provider holds alpha and beta and allows both to the tool. This prevents provider restrictions from masking a missing authorization decision. Its counter sits at provider entry. Pause a controlled response to test cancellation during a read. Keep the frozen-permissions comparator confined to test fixtures.

## What changes outside the local host

| Deployment concern | Required invariant |
|---|---|
| Identity adapter | Produce independently verified instance evidence. A host or shared service account alone is insufficient. |
| Transport | Protect caller evidence and assignment handles. Verify peer and intended audience. |
| Distributed state | Preserve ordering between cancellation acknowledgement and subsequent decisions. Fail closed on uncertainty. |
| Provider adapter | Only the protected tool has provider permissions. Check the same canonical target that the adapter executes. |
| Result delivery | Recheck before release and return only approved fields to the authenticated recipient. |

The host, verifier, authority, clock and tool are trusted. This design does not isolate hostile processes sharing host privileges, prevent theft of both identity proof and handle, or control alternate provider credentials. The tool's standing privilege remains a residual risk.

## Deferred decisions

No wire format, network API, production identity provider, database, task runner or cloud is required by the contract. Evaluate a second deployment before extracting runtime abstractions. A2A may transport assignments. WAG may establish independent access grants. Neither supplies the owner's authorization decision.

## Worker binding

The host and in-memory authority share a lifetime. The host reserves a fresh alias for each execution and pins the launcher’s instance evidence. Only the trusted adapter may establish that a live channel belongs to that execution. Reject missing or ambiguous evidence. Recheck on admission and release. Unbinding prevents further use even while the worker drains. Never reuse a retired alias while the authority retains assignments.

Workload identity alone can span instances. A renewed credential may keep its binding only with independent continuity evidence from the launcher. A replacement needs fresh approval even when its workload identity matches. The authority sees worker aliases and never parses provider credentials.
