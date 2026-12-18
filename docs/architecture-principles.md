# Foundational architectural principles

How can an organization delegate sensitive work while retaining control over authority, knowledge and consequences?

Use these principles when designing a change or reviewing a claim. The [architecture requirements](../ARD.md) define the trust boundary and decision rules. The [specification](../SPEC.md) defines observable checks. Use the [domain vocabulary](../CONTEXT.md) consistently.

**Implemented** means the linked local path enforces the stated behavior within its trust assumptions. **Partial** means a narrower behavior exists and the remaining policy is proposed. **Proposed** describes design intent. A proposal grants no permission and adds no work to the current milestone. Status follows the code in this checkout. A feature branch, simulation or passing local test alone cannot establish a production guarantee.

## Intelligence and execution

### P01 · Intelligence is separate from authority — Implemented

An agent may identify work and propose a plan. The owner decides whether to commission it. A proposal carries no credentials or permission to read. In the [Playground investigation](../examples/example-app/runtime/run.mjs), denying the proposal starts zero workers. The [single-worker lab](../examples/example-app/guided.mjs) also demonstrates that starting a worker grants zero reads.

### P01a · Agency belongs to the agent. Authority originates with the organization. — Partial

An organization commissions an agent to pursue an objective within explicitly governed boundaries. The agent independently determines how to pursue that objective, may request changes to its authority and may relinquish authority it no longer needs. The organization retains control over the scope, duration, delegation, disclosure and consequences of that authority throughout its lifecycle.

**Implemented:** P01 and P23 separate proposals from owner approval. The [authority](../authorization.py) requires the owner to close an assignment.

**Proposed:** An agent may request access under preapproved organizational policy and surrender its own assignment early. The trusted host enforces both decisions. Under P06, surrender before the release decision must withhold a pending result while an independent assignment remains usable.

### P02 · Execution is separate from reasoning — Partial

Use a model for discovery or selection when judgment helps. Use deterministic code for explicit rules. The [Guided worker](../examples/example-app/runtime/agent.mjs) checks stock and pickup thresholds in code. Having a live orchestrator commission deterministic order specialists and explain their verified findings remains proposed.

### P03 · Execution identity is instance-specific — Implemented

Bind a verified instance to its own worker alias. Replacing the execution requires a fresh binding and approval, even for identical software. Reserve retired aliases for the lifetime of the host fixture. The [replacement test](../examples/example-app/test/binding.test.mjs) checks orderly retirement and zero reads on the prior assignment. Unexpected crash recovery is a separate question.

## Authorization and control

### P04 · Authority is temporary and task-scoped — Implemented

Bind one owner, worker, operation, canonical resource, recipient and deadline to an assignment. A handle identifies the assignment. Caller identity comes from the verified channel. Never combine permissions across assignments. [Core checks T1–T5](../SPEC.md) cover changed targets, copied handles, cancellation, completion and expiry.

### P05 · Authorization is independently governed — Implemented

The owner approves scope under policy. The trusted host enforces it independently of the requesting agent. The [Playground bridge](../examples/example-app/runtime/bridge.mjs) separates control commands from worker requests and the [host](../examples/example-app/runtime/host.py) retains handles. Other adapters must preserve the [trust boundary](../ARD.md) even when handle delivery differs.

### P06 · Recheck authority at each protected decision — Implemented for reads

The [protected tool](../authorization.py) checks before provider access and again before releasing filtered data. Deny when identity or authority is uncertain. Cancellation before invocation means zero reads. Cancellation after an admitted lookup but before the release decision can mean one read and zero releases. A delivery authorized before cancellation may finish. Already disclosed data cannot be recalled. See [T4, T6 and T7](../SPEC.md).

### P07 · Revocation terminates authority. Compensation addresses consequences. — Partial

Revoking one assignment leaves the worker and unrelated assignments able to continue under their own permissions. [Cancellation tests](../tests/test_authorization.py) cover reads. **Proposed for writes:** recheck at commit where supported, prefer atomic enforcement by the provider, and define when to retain, reverse or escalate a committed effect. Recovery needs independent authority. A pre-commit check alone leaves a race.

## Evidence and organizational knowledge

### P08 · The lifetime of an agent's authority and the lifetime of its evidence can be different. — Partial

The host can record that a lookup occurred even when release is denied. A [read receipt and denial reason](../examples/example-app/runtime/host.py) establish what happened. They cannot reconstruct the source data. **Proposed:** separately authorize retention, quarantine, deletion and any later release. Ending an assignment alone decides none of those policies.

### P09 · Agents are ephemeral. Organizational knowledge is durable. Authority is temporary. — Proposed

The organization could retain verified evidence independently of worker memory. Before automatic reuse, the host must check current requester and recipient permissions, permitted purpose, task compatibility, integrity and freshness. Release only permitted provenance and observation time. A positive finding for three units cannot establish availability for five. Reuse never transfers the original assignment.

### P10 · Evidence must be independently verifiable — Partial

In the [Playground host](../examples/example-app/runtime/host.py), the host computes the expected answer from the admitted observation and binds it to the worker, assignment key and request ID. A publication attempt consumes that temporary record, even on rejection. The [binding tests](../examples/example-app/test/binding.test.mjs) check wrong workers, contradictions and replay.

**Proposed:** preserve protected immutable snapshots or verifiable references with source, observation time, integrity evidence and the applicable rule version. Match review to risk. Prefer deterministic checks for explicit rules, independent source review for judgments and human approval where consequences warrant it. Agreement between models alone cannot establish correctness.

### P11 · Verification and revalidation are distinct responsibilities — Partial

Verify the claim against the observation the worker received. The [host](../examples/example-app/runtime/host.py) does this for bounded findings. A later move from east to west cannot make a correct historical observation wrong.

**Proposed:** independently decide whether that observation can support today's task. Apply the stricter of the resource owner's and approved task's maximum ages, measured from observation. If the task requires a new lookup or the evidence is stale, check current authority before any new read. Reuse must never reset the observation time.

## Information governance and confidentiality

### P12 · Minimize disclosure — Partial

The [protected tool](../authorization.py) filters provider output to an allowed field. The Guided stock worker still receives a count. **Proposed:** bind the quantity to the approved order and disclose only sufficiency when that answers the question. Letting a caller vary quantities can reveal the count through repeated comparisons.

### P13 · Publication is independently authorized — Partial

Distinguish provider access, release to the worker and publication of a finding. The [Playground publication check](../examples/example-app/runtime/host.py) requires matching evidence, a verified worker and successful assignment completion. It does not implement arbitrary third-party disclosure.

**Proposed:** evaluate the specific recipient, purpose and derived finding separately. A sales representative could receive “sufficient stock for this order” without direct inventory access if policy permits. After worker revocation, any host disclosure requires separate authorization and must respect an explicit prohibition on publication.

### P14 · Account for every observable response — Partial

> **Confidentiality must account for everything a recipient can observe, including what the system refuses to say.**

The [core](../authorization.py) uses generic external denials and [T8](../SPEC.md) checks restricted audit content. **Proposed:** compare what an unauthorized recipient observes when evidence exists versus when it is absent. Check response content, timing, errors, visible activity, provenance, freshness metadata and repeated queries. Redacted logs alone cannot establish resistance to inference.

## Worker lifecycle

### P15 · Authority is always ephemeral. Execution is policy-driven. — Partial

Every assignment must have bounded, independently revocable authority. Worker lifetime and reuse depend on task sensitivity, trust boundaries and isolation requirements. Reusing a worker never extends a previous assignment.

**Implemented:** the [Playground lifecycle tests](../examples/example-app/test/run.test.mjs) show that a verified worker can remain alive after revocation, receive a fresh assignment and later exit. A [replacement worker](../examples/example-app/test/binding.test.mjs) needs its own binding and approval. These checks establish who may act. They do not establish that prior data has been erased.

**Proposed:** permit reuse only when policy explicitly allows it and the runtime can demonstrate the required isolation, including any retained memory, files, connections and shared model context. Otherwise commission a fresh instance with the required isolation. If that isolation is unavailable, decline the task. Test that a second assignment cannot observe a marker left by the first across a prohibited boundary.

## Credential lifecycle

### P16 · Mediate capabilities by default. Require explicit policy to distribute credentials. — Partial

Ephemeral Agents is an authorization framework. By default, the worker requests a scoped operation and the protected tool uses provider credentials on its behalf. Permission to perform the operation grants no right to receive those credentials. Credential possession alone never establishes task authorization.

**Implemented:** the [provider adapter contract](../ARD.md#what-changes-outside-the-local-host) reserves provider permissions for the protected tool. The [Playground PostgreSQL adapter](../examples/example-app/runtime/storage.py) uses a per-request `NOLOGIN` role for attribution. Workers receive no database credentials. An assignment handle is a reference to authority, not a provider credential. See [PFL-023](../PITFALLS.md#postgresql-agent) for the risk of a direct database route.

**Proposed:** support direct credential delivery only under an explicit policy identifying the recipient, resource, permitted operations and lifecycle controls. This requires revising the provider adapter contract before enabling it. Keep shared credentials behind the tool. For sensitive work, isolate credentials per assignment. Bound issuance and renewal by the assignment deadline even if the worker lives longer.

Require the provider to enforce the approved scope and end access on cancellation, completion or expiry. Test both a new connection and an already-open session after revocation. If the required guarantees cannot be enforced, keep access mediated or deny the operation. Never fall back to distributing credentials when mediation fails.

## Deployment and integration

### P17 · Authorization semantics are portable across deployment boundaries — Partial

Authorization decisions must preserve consistent security guarantees regardless of whether the engine is embedded, deployed as a sidecar or operated as a distributed service. Enforcement must occur at a trusted boundary that the requesting worker cannot bypass.

**Implemented:** the [local tests](../tests/test_authorization.py) and [Docker worker suite](../tests/docker_suite.py) exercise the same Python authority with different worker launchers and identity checks. Both use a trusted host. This demonstrates worker portability within that boundary. It leaves distributed decision consistency untested.

**Proposed:** start with an SDK, then support an embedded runtime and framework middleware around one portable core. Each integration must preserve [the same trust contract](../ARD.md#what-changes-outside-the-local-host). A worker that skips an SDK or middleware hook must still encounter enforcement at the protected resource boundary.

Before claiming equivalent behavior, replay [T1–T9](../SPEC.md) for each deployment. For replicas, retry an approval through a second instance and verify one assignment with the original deadline. After one instance acknowledges cancellation, a retry through another must cause zero provider calls. A pending lookup must withhold its result if cancellation precedes the release decision.

## Policy enforcement and offline operation

### P18 · Enforce authoritative policy independently of propagation — Partial

For online decisions, enforce the latest committed applicable policy and current assignment state at each protected boundary. Deny when either is uncertain. A cached allow, delayed notification or pending cleanup job must never extend authority.

**Implemented:** the [local authority](../authorization.py) fixes its approval rules at startup and checks live assignment state at invocation and release. The [outage and restart tests](../tests/test_authorization.py) cover denial, recovery and invalidation of old handles after restart. See [PFL-013](../PITFALLS.md#local-authorization).

**Proposed:** validate cached policy revisions against authoritative state before allowing access. Enforce a committed restriction immediately while retiring affected assignments asynchronously. Test by withholding an update notification from one replica and pausing cleanup. A subsequent prohibited request there must cause zero provider calls, even if the assignment still appears active.

### P19 · Offline authority is explicit, bounded and independently verifiable — Proposed

Fail closed by default. An outage alone cannot activate offline access. This exception would require an explicit change to the [current online enforcement contract](../ARD.md#lifecycle-and-timing). The local lab runs without a network because its authority is present.

Before disconnection, require explicit permission under all applicable policies and acceptance of delayed revocation. Organizations and users may narrow access within mandatory limits. Bind a verifiable capability to one execution, assignment, operation and resource. Enforce the shortest applicable lifetime, bounded by the assignment deadline, with trusted time and replay protection. Deny if any constraint cannot be verified or immediate revocation is required.

On reconnection, reconcile the local decision and observed effects with central revocation history. If a valid local capability allowed an operation after central revocation, record **locally authorized, revocation conflict**. Quarantine permitted evidence until policy resolves the conflict. Block publication, reuse and automatic compensation during review. Any later disclosure or corrective action requires separate authorization under P13 or P07.

Test revocation during a partition followed by a locally permitted operation and reconnection. Verify that the audit preserves both decisions, no quarantined finding is released, and replay or expiry cannot restore authority.

## Time and decision ordering

### P20 · Time is a trusted and bounded authorization input — Partial

Account for the source, accuracy and uncertainty of time used for authorization and reconciliation. Applicable policies may set tighter uncertainty limits for sensitive resources. If authorization depends on event order and the available evidence cannot establish it, quarantine the evidence under P19. A tolerance never resolves ambiguous ordering by itself.

**Implemented:** the [local authority](../authorization.py) uses an injected host clock and serializes assignment decisions and closure under one lock. At the deadline the assignment expires, including when a lookup began earlier. The [deadline tests](../tests/test_authorization.py) exercise both admission and release. The event journal is in memory.

**Proposed:** start persistence with a monotonically increasing decision revision within one authoritative history. Assign revisions in the same serialized transaction as the decisions they order. Identify a decision by its history and revision. Preserve deadlines separately. Verify that concurrent cancellation and release produce a committed order consistent with the result.

For disconnected events, use trusted time bounds and verifiable causal relationships where available. If the possible execution interval overlaps the revocation interval and no independent evidence establishes order, quarantine the result. A later ingestion revision records when the authority learned of the event. Trace identifiers may correlate observations but cannot establish authorization or commit order.

## Audit and observability

### P21 · Observability is interoperable and independent of authorization — Partial

Correlate authorization events across systems using interoperable standards where appropriate. Trace context must never establish authority. Preserve required security evidence independently of telemetry sampling, filtering, transport and availability.

**Implemented:** the [local authority](../authorization.py) records structured decisions in memory. Request IDs correlate invocation and release. Assignment references connect related decisions without exposing usable handles. The [redaction tests](../tests/test_authorization.py) check what the journal contains. This journal has no durability guarantee.

**Proposed:** for sensitive operations, durably commit each required decision before crossing its boundary, including provider invocation and result release. If recording fails, withhold that action. Record observed effects separately so an approval cannot be mistaken for completed work. An optional filtered exporter such as OpenTelemetry may lag or fail without changing the decision.

For lower-risk operations, allow protected, durable local buffering only under explicit policy with limits on age and capacity. Stop affected operations if the buffer cannot accept records or exceeds policy limits. Reconcile by stable event ID so retries cannot duplicate records. Buffering never relaxes P18 or grants offline authority under P19.

Test journal failure before invocation and again before release. Expect zero provider calls in the first case and one call with no disclosure in the second. Separately disconnect the telemetry collector, exhaust an approved buffer and verify recovery without gaps or duplicate records.

## Revocation during failures

### P22 · Revocation takes precedence over continued access — Partial

Grant authority only after mandatory approval records commit. If the primary audit journal fails, an authenticated owner must still be able to withdraw authority through an independently durable revocation path where available. Acknowledge revocation only after durable confirmation. If the current revocation state cannot be established, deny affected protected operations. Reconciliation must never reactivate a terminated assignment.

**Implemented:** the [local authority](../authorization.py) serializes closure and authorization decisions in memory. [Cancellation and outage tests](../tests/test_authorization.py) check that a cancelled grant stays unusable after recovery and that independent assignments survive targeted cancellation. [PFL-054](../PITFALLS.md#local-authorization) documents how an interrupted journal write can leave a missing cancellation event. The current host has no durable emergency registry.

**Proposed:** record a minimal, idempotent revocation independently of the failed journal. Require online enforcement points to check that record before allowing access. Reconcile the full audit history after recovery. An outage cannot issue new offline authority. A previously issued P19 capability may remain usable within its approved bounds until expiry or reconnection. Prohibit that exception wherever immediate revocation is mandatory.

Test with journal writes disabled. Confirm that a committed emergency revocation blocks the next read and any pending release. If confirmation also fails, deny affected access and report the revocation as unconfirmed. Restore both stores, replay the request and verify one effective revocation with no restored access.

## Commissioning and resource limits

### P23 · Commissioning and delegation are independently governed — Partial

An agent may request work outside its own scope. The resource owner must independently approve the specialist's assignment. An agent may delegate only authority it holds and has explicit permission to delegate. A commissioning relationship alone grants no access to a specialist's resources or findings.

**Implemented:** the [commissioner](../examples/delegation/review.py) separates discovery from owner approval. The [independent review tests](../tests/test_delegation.py) show that cancelling one peer leaves the other able to finish. These are sibling assignments.

**Proposed:** record who requested each assignment separately from who approved it. Let explicit policy determine which children require an active parent. After parent revocation, test that dependent work makes no new reads and withholds pending releases even before cleanup runs, while independently authorized work without that dependency can continue.

### P24 · Execution is constrained by hierarchical resource budgets — Proposed

Share a budget across the investigation. Reserve capacity for specialists where needed and enforce organization, investigation, assignment and resource-owner limits together. An agent may request more capacity but may allocate only the available capacity it has permission to delegate. A reservation reduces the shared pool immediately.

Reserve capacity atomically before execution. Count confirmed provider reads even if release is denied. Charge each operation once across retries. On completion explicitly release unused capacity after confirming retirement. On failure or reservation expiry, trigger reconciliation. Confirm retirement before returning unused capacity and keep uncertain operations reserved until their outcomes are established.

Test two concurrent requests for the last read. Only one may proceed. For a retired specialist with 20 reserved reads, five confirmed and two uncertain, return 13 to the pool. Replaying recovery must return zero additional reads. If one uncertain read occurred and the other did not, charge one and return one.

## Authorization references and cryptography

### P25 · Authorization references and secrets have independent lifecycles — Partial

Separate the non-secret assignment reference used for correlation from the material used to exercise authority. Minimize recoverable secrets in persistent storage. Verify the execution independently. Retries, key replacement and recovery must preserve the original scope and deadline and must never revive terminated authority.

**Implemented:** the [Playground host](../examples/example-app/runtime/host.py) keeps the opaque handle in memory and adds it to the worker's resource request. The [authority](../authorization.py) records a separate reference in its journal. The [authorization tests](../tests/test_authorization.py) cover copied handles, owner-scoped retries and restart invalidation.

**Proposed:** keep local references host-mediated. For distributed deployments, let trusted policy select the required proof of possession. Bind the proof key to the approved execution, verify the intended request and audience, and reject replay. Never fall back to a weaker mode when required proof is absent. Test that a copied reference or handle without the required proof causes zero provider calls and that valid proof cannot override revocation. After a local restart, require a fresh binding and approval under P03.

### P26 · Support cryptographic agility and long-term verifiability — Proposed

Choose cryptographic protection for the lifetime of the secret or evidence and the period during which it must remain verifiable. Support controlled key rotation and algorithm migration, including transitions to post-quantum standards where required. Keep those choices independent of the authorization rules.

For signed evidence, preserve the original signed material, format version, algorithm and key identifier. Apply trusted verification policy independently of the record's claims. Test a rotation with historical evidence, a new signing key and a retired key. Verify permitted historical records, reject unauthorized new use of the retired key and report unverifiable evidence explicitly. Migration must preserve provenance without restoring expired authority.

### P27 · Verify authorization history according to resource sensitivity and trust boundaries — Proposed

Use verified event history to reconstruct assignment state. If the reconstruction disagrees with stored state, preserve both accounts and block affected reads and releases until reconciliation. If the affected scope is unknown, block the whole authority. Reconciliation must never revive an old grant.

For [Milestone 7](https://github.com/tyree88/ephemeral-agents/issues/111), verify event order, transitions and agreement with stored assignments locally on one trusted host. Test both directions of an active/cancelled conflict. Neither may produce a provider call or disclose a pending result. After restart require fresh execution authentication and owner approval, even when the records agree.

Restoring an older snapshot can remove a cancellation from both records while leaving them consistent. Local checks cannot establish that the latest events survived. Longer term, trusted policy determines what evidence is required based on resource sensitivity and whether work crosses organizational boundaries. When policy requires an independent checkpoint, test a snapshot older than that checkpoint and an unavailable checkpoint. Deny affected operations in both cases.

### P28 · Separate approval history, current authority and disclosure — Proposed

Preserve the original approval as an immutable receipt. On retry, evaluate current authority separately and disclose only what organizational policy permits each recipient to see. A receipt cannot authorize a provider call, extend a deadline or reopen an assignment.

Tell the verified worker when its own assignment has ended. Disclose the reason only if organizational policy permits it. Keep the cause available to authorized reviewers. Under P14, protect the existence of other workers' assignments. If the host cannot verify current status, withhold access without claiming the assignment has ended.

Test a cancellation during a read. Withhold the pending result. With reason disclosure disabled, the worker must see the same ended status for cancellation and expiry. With disclosure enabled, show the permitted cause. A retry must preserve the original decision and produce zero additional reads. An unrelated caller must learn no more than for an unknown assignment.

## Recovery after authorization failures

### P30 · Agents choose among permitted recovery actions and must follow mandatory ones — Proposed

Organizational policy defines which recovery actions are optional, recommended, required or prohibited. The agent chooses among permitted options. A recommendation leaves that choice open. When policy mandates an action, the trusted host performs it or verifies completion before allowing affected work to continue. If completion cannot be confirmed, keep that work blocked.

Apply the mandate at its declared scope. Ending one assignment need not retire the worker under P15. Recovery never extends a deadline, resets a budget or grants access. Recheck current policy before each retry. Under P14 and P28, disclose only permitted options and reasons.

Test a worker with two independent assignments after a temporary failure on one. When policy recommends owner review but permits a retry, allow a retry within budget. When review is mandatory for that assignment, an attempted bypass must produce zero additional provider calls or disclosures. The other assignment remains usable. After review, confirm that a cancellation still prevents retry.

### P31 · Emergency restrictions can only narrow authority — Proposed

An authenticated resource owner may impose emergency restrictions within the boundaries the organization assigns to that owner. Enforce every applicable restriction. A resource owner cannot lift an organizational restriction or affect another owner's resources. Removing one restriction leaves all others in force.

Under P18 and P22, enforce a committed restriction at approval, invocation and release without waiting for notifications or assignment cleanup. Retire revoked assignments asynchronously under P32. Deny affected operations when current restrictions cannot be verified. Lifting a restriction grants no access and never revives a terminated assignment.

Test with cleanup paused. Restrict Alpha during a read and withhold the result. Reject new Alpha approvals and retries without another provider call. Keep independent Beta access working and reject the Alpha owner's attempt to restrict Beta. Add an organizational block on Alpha, then remove the owner's block. Alpha must remain blocked. After retirement and removal of both blocks, require fresh approval.

### P32 · Suspension permits conditional resumption. Revocation is final — Proposed

Organizational policy may explicitly suspend an assignment. If the choice between suspension and revocation is uncertain, default to revocation. Both block new invocations and pending releases immediately. Record revocation before acknowledging it under P22. A revoked assignment remains unusable even if the emergency restriction ends before cleanup runs.

Lifting a restriction alone never resumes an assignment. The trusted host must verify that current policy permits resumption, all applicable restrictions have cleared and any required reauthentication, owner approval or additional checks have succeeded. If verification is unavailable, keep access blocked. Suspension preserves the original scope, deadline and remaining budget. Expiry, completion or revocation during suspension requires a new assignment for further work.

Test with cleanup paused. Lift the restriction and retry both a revoked and a suspended assignment. Neither may reach the provider before the resumption checks pass. After successful checks, only the suspended assignment may proceed. Repeat with the original deadline elapsed and expect zero provider calls. A result withheld during suspension must never be released by resuming.

## Collaboration

### P33 · Govern what agents can learn and accomplish together — Proposed

Authorize each participant independently under P23. Also evaluate what recipients can infer from combined findings and what participants can accomplish through combined actions. Permission to discover, request, commission, act or receive a finding grants none of the other permissions. Collaboration never transfers a participant's authority.

Organizational policy defines the protected facts, shared limits and participants whose activity must be considered together. Before disclosure or action, the trusted host checks relevant prior and pending decisions across agents and assignments. Changing workers must not reset those limits. If the required history is unavailable, withhold the affected output or action. Apply P14 to refusals too.

Test two specialists reporting on the same stock snapshot to one recipient. If exact stock is confidential, prevent the recipient from learning both that three units are available and that four are not. Repeat in reverse order and concurrently. Separately, give two workers a shared five-unit limit under P24. Concurrent requests to reserve three units each must commit at most one reservation, even if both workers are individually eligible.

### P34 · Apply collaboration boundaries even without a declared relationship — Proposed

Organizational policy defines which activities the trusted host must consider together under P33. Use verified facts such as the ultimate recipient, protected resource, evidence revision, customer or shared objective. Apply every relevant boundary, including across separate commissions and intermediaries. Agents need not communicate directly or declare a relationship for their combined effects to matter.

A shared attribute matters only where policy makes it relevant. Correlating activity grants no permission to communicate, inspect another assignment or learn who else participated. If a required link cannot be verified, withhold the affected action or disclosure. A different request key or worker cannot bypass a shared limit.

Test two independent reviews with different keys and no direct contact. Under a rule protecting exact stock per recipient and inventory snapshot, route one finding through a relay to the same verified recipient. Enforce the combined disclosure limit even through the relay. Repeat with an unrelated product and confirm that the first product's limit does not block an otherwise permitted finding.

### P35 · Agent communication requires independent, temporary authorization — Proposed

Even within one organization, agents need explicit, time-bounded permission to communicate. Bind permission to verified participants, purpose, message types, direction and deadline. Permission to ask a question does not automatically permit a reply, access to a resource or forwarding to another recipient.

Start with the trusted host mediating every exchange. Check permission at send time and again before delivery, including the disclosure limits in P33 and P34. Organizational policy may later permit other communication modes only where they enforce the required checks. If those checks are unavailable, withhold the message.

Test two agents in the same organization with valid resource assignments. Without communication permission, deliver nothing. Authorize one question and a bounded reply. Reject forwarding to a third agent. Revoke communication while the reply is pending and verify that the host withholds it while unrelated resource assignments remain usable.

### P36 · Agents may propose declassification. An independent authority must approve it — Proposed

Derived findings inherit applicable restrictions from every source. An agent may propose a less restricted representation. Only a trusted enforcement component independent of the proposing agent may authorize that change under organizational policy. Verifying a claim under P10 does not establish permission to disclose it.

Start with explicitly approved transformations. Bind the decision to the source evidence, exact output, permitted recipients and purpose. Preserve provenance and the original evidence restrictions. Before release, recheck current policy, communication authority and what recipients could infer from prior and pending disclosures under P14 and P33–P35. Withhold the output if any required check cannot be completed.

Test a specialist proposing an availability answer from a confidential stock count. Permit only the approved Boolean for the authorized order and recipient. Reject a self-declared public label, an added count or reuse for another purpose. Withdraw permission after verification and confirm that the correct answer is withheld.

## Capability discovery and least privilege

### P28a · Capability discovery is independently governed — Proposed

The organization controls which capabilities an agent may discover, request, exercise and delegate. Evaluate each permission independently for the verified execution and its active commission. Discovery grants no access to the underlying resource. Under P14, descriptions, recommendations and denials must also respect discovery policy.

Policy may use independently verified evidence under P10 and P11 to make a capability discoverable. Test that a verified discrepancy at one warehouse reveals only the permitted options for that warehouse. An unsupported claim must reveal nothing new. Discovery alone must cause zero protected inventory reads.

### P29 · Agents actively minimize their own authority — Proposed

The agent should use the least authority sufficient to achieve a correct, verified outcome. Reuse permitted evidence when sufficient, request only the scope and duration needed, reassess after each finding and relinquish unnecessary assignments under P01a. Surrender never restores spent budgets or erases prior disclosures.

For each operation and context, organizational policy may **recommend** a narrower operation or **require** it. A recommendation leaves an otherwise permitted choice to the agent. A requirement blocks broader access unless a policy-defined exception is independently established. The agent may explain the unresolved question, cite evidence and request a bounded next step. The authority checks the commission, the limits of narrower options, evidence validity and current policy. Route exceptions to the owner only where policy permits review. An explanation alone grants no authority.

Test the same request under both modes. If a summary answers the commissioned question, enforcement must prevent a detailed read. If verified evidence establishes a permitted exception, grant only the relevant records and fields for a bounded period. Reject stale or unrelated evidence. Recheck at invocation and release under P06.

### P30a · Broader authority requires proportionate justification — Proposed

An agent may request additional authority when existing evidence and available capabilities are insufficient to accomplish its commissioned objective. Organizational policy determines the justification, evidence and approval required. The authority independently evaluates the request, may offer a narrower alternative and may require continued justification for retaining access. An agent's explanation alone grants no authority.

The organization may keep decision criteria confidential. Ask the agent to identify the unresolved question and cite permitted evidence without requiring it to know a hidden rule. Under P14, P28 and P28a, decide separately what the requester may learn. Restrict detailed reasons to authorized reviewers. Offer only alternatives whose existence and relevance may be disclosed. Accepting an offer requires a fresh authorization decision under current policy.

Test two denied requests that differ only in a protected fact. Where policy conceals that difference, compare the visible reasons, alternatives, timing and review status across repeated requests. If a different decision would itself reveal the protected fact, keep that decision inside an authorized review process and expose only a permitted outcome. Test that an offer accepted after withdrawal cannot restore access.

## Agent collaboration

### P31a · Agents collaborate through independently governed communication — Proposed

Agents may initiate and sustain conversations, exchange permitted context, request work, seek clarification, challenge findings and negotiate alternatives in pursuit of commissioned objectives. Organizational policy independently governs discovery, communication, disclosure, delegation and commitments. Communication alone confers no operational authority.

Under preapproved policy, agents may establish a temporary working relationship for a specific purpose. Check both participants' permissions before sharing context. Each may decline or end the relationship. Recheck the permitted audience and purpose before releasing each protected message, including queued replies.

Test closing a conversation while a reply awaits release. Withhold the reply and reject attempts to reopen the relationship by replaying an invitation. An unrelated conversation between the same participants must remain usable.

### P32a · Collaboration is a means of minimizing authority — Proposed

An agent should consider whether an authorized specialist can satisfy its objective through a bounded determination before acquiring additional direct access. Each participant remains independently responsible for authorization, evidence and disclosure. Collaboration must preserve organizational restrictions across the entire interaction.

Under P23 and P29, assess the authority exercised and information disclosed across all participants. A specialist must independently establish that it may act for this purpose and share the proposed finding with this recipient. Apply P14 to the combined information revealed by repeated questions and counteroffers.

Test whether Sales can obtain an approved payment option without access to credit records. Verify that Finance withholds restricted details even when Sales asks through another agent, and that discussing an option cannot commit the organization to it.

### P33a · Working relationships are temporary, purpose-bound and independently governed — Proposed

Agents may autonomously discover, establish, negotiate and conclude working relationships under preapproved organizational policy. Each relationship has an explicit purpose, verified participants, permitted interactions and a bounded lifetime. Participants retain independent agency and authority. Relationship establishment grants only the communication and collaboration permissions explicitly approved. Continued collaboration, operational access, disclosure and delegation remain independently governed.

Work may continue across executions. Suspend the affected participation until the authority can exclude the previous execution from further decisions, verify the replacement under P03 and approve its participation under current policy. Preserve the original relationship deadline and budget history. Independently authorize disclosure of the minimum context needed to resume. A replacement inherits no assignments, credentials or rights to prior messages. Require fresh approval for any operational access.

Test a handoff while a reply awaits release. Reconnect the previous worker and verify that it cannot act through the relationship. Neither worker may use the old assignment. Withhold the queued reply unless a new disclosure decision permits delivery to the replacement. Confirm that the replacement can continue from an authorized summary without repeating completed work or reopening an expired relationship.

### P34a · Organizational responsibilities may outlive individual executions — Proposed

An organizational agent may maintain continuing responsibilities, governed knowledge and outstanding obligations across multiple execution instances. Replacement executions must independently establish their identity, eligibility to resume work and permission to receive recovery context. Continuity of responsibility never implies continuity of operational authority.

Policy may keep a worker running continuously or start a fresh worker when an event requires attention. The persistent identity identifies who is responsible even when no worker is running. An event may prompt the host to evaluate pending work. Neither the event nor the organizational identity authorizes an execution to read a message, use a tool or make a commitment. Apply P03, P06 and P33a in both modes.

Test a specialist reply that arrives after the requesting worker exits. Deliver the event twice. Verify that a freshly bound worker can resume the obligation once, obtain only permitted context and use none of the previous worker’s assignments. Repeat with the relationship revoked before release. Withhold the reply and preserve the unresolved obligation for authorized review.

## Activation and execution lifecycle

### P35a · Activation is independently governed — Proposed

An event may establish a reason to evaluate work or initiate an execution. Activation does not establish authority to access protected information, resume a commission, exercise a capability or make a commitment. Each protected decision remains subject to independent authorization under current policy.

Simultaneous workers of the same organizational agent share no authority or context by default. Apply P28a, P31a, P32a and P33a to discovering one another, exchanging messages and requesting work. Even the existence of another execution or commission may be confidential under P14.

Test two workers with the same organizational identity and different commissions. Neither may list the other's work or use its handle. Permit a specific question and verify that only the authorized finding crosses between them. Revoke the relationship before release and withhold the pending reply.

### P36a · Agents actively minimize unnecessary execution — Proposed

An agent should preserve outstanding obligations, register permitted future dependencies and relinquish unnecessary execution resources when no immediate work remains. Organizational policy governs activation, scheduling, concurrency, execution duration and resource consumption. Retiring an execution must not abandon organizational responsibilities.

Before planned retirement, the host must confirm that outstanding work and its resumption conditions are durably recorded or accepted by another authorized participant. If confirmation fails, keep the obligation unresolved and invoke the approved recovery process. Waiting never extends an assignment or relationship deadline.

Test a reply arriving between registration and worker exit. Verify that the obligation survives retirement and that duplicate delivery produces no duplicate commitment. Repeat with registration unavailable. The host must not report a successful handoff or silently discard the obligation.

## Applying the principles

Keep the authorization core portable. Use synthetic data and local inference by default. A2A, SPIFFE/SPIRE, Vault, Kubernetes and cloud services remain optional. Keep domain-specific rules in the relevant tool or application. Preserve auditable decisions without recording credentials or unrestricted provider payloads.

For a change, identify the affected principles and a scenario that could disprove the claimed behavior. Check the actual effects at the boundary, including provider calls, disclosures and worker exit where relevant. Follow the [pitfalls guide](../PITFALLS.md#checks-and-maintenance) for regression evidence. Update status and links when behavior changes.

Run the core suite from the repository root with `python3 -m unittest discover -s tests`. For the Playground, use the [setup instructions](../examples/example-app/README.md) and run `npm run guided` and `node --test test/binding.test.mjs test/run.test.mjs` in `examples/example-app`. These checks exercise local implementations. The proposed capabilities above still require their own acceptance tests.
