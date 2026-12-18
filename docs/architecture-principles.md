# Foundational architectural principles

The design gives the organization control over objectives, permitted actions and limits. Within those limits an agent should be free to choose how to work. A trusted host checks each protected action, verifies the evidence and decides what may be disclosed. A worker can stay alive after losing access. A responsibility may continue after a worker exits, but a new execution must establish its own authority.

Use these principles when designing a change or reviewing a claim. The [architecture requirements](../ARD.md) define the trust boundary and decision rules. The [specification](../SPEC.md) defines observable checks. Use the [domain vocabulary](../CONTEXT.md) consistently.

**Implemented** means the linked local path enforces the stated behavior within its trust assumptions. **Partial** means a narrower behavior exists and the remaining policy is proposed. **Proposed** describes design intent. A proposal grants no permission and adds no work to the current milestone. Status follows the code in this checkout. A feature branch, simulation or passing local test alone cannot establish a production guarantee.

## Design decision and current implementation

[ADR 0001](adr/0001-trusted-runtime.md) adopts an application-managed local runtime as the design direction. The organization governs authority. The trusted application supervisor manages the runtime and workers. It may exercise only delegated rights. The runtime owns live enforcement, trusted adapters mediate provider access, and worker SDKs cannot authorize their own requests. An organization-managed host shared across applications remains a future option.

**Verified today.** The Python host checks protected reads and controls provider effects. The optional Rust library evaluates facts supplied by Python. It cannot establish their freshness. The local SQLite fixture uses the Python host. The independent Rust process, cross-language clients and default cutover still need separate evidence.

## How to read this register

Of the 47 principles, **5 are implemented locally**, **21 have partial coverage** and **21 are proposals**. Each status applies only to the named behavior and deployment.

The baseline is [merged revision ae302bd](https://github.com/tyree88/ephemeral-agents/commit/ae302bddebb4ccf853b671a76c3577086e436e5c). Read P01 with [P37](#p37) for the division between an agent's choices and the organization's authority. Start with [P29](#p29) for the next experiment. [Verification and open questions](#verification-and-open-questions) connects the design to reproducible checks.

| Decision | Principles | Boundary |
| --- | --- | --- |
| Who can commission and execute work? | [P01–P07](#p01), [P37](#p37) | A proposal, instance identity and active assignment answer different questions. |
| What can be retained or disclosed? | [P08–P14](#p08), [P36](#p36) | Verification establishes whether a claim is supported. Publication requires its own decision. |
| What can survive a deployment change or failure? | [P15–P22](#p15), [P25–P28](#p25), [P30–P32](#p30) | Reuse, restart, replay and recovery do not extend access. |
| What should an agent request or give up? | [P23–P24](#p23), [P29](#p29), [P38–P39](#p38) | The commission defines sufficient evidence. Policy determines the available routes. |
| How can agents work together? | [P33–P35](#p33), [P40–P42](#p40) | Authorize messages and operations separately. Evaluate combined effects across agents. |
| What persists between executions? | [P43–P45](#p43), [P47](#p47) | Preserve identity and obligations without inheriting another execution's grants or context. |
| What can change under a live assignment? | [P46](#p46) | Verify the approved definition and the implementation serving it independently. |

### Stable identifiers

The earlier PR numbered P01–P28 and P30–P36. Those identifiers retain their meanings. The working draft filled the gap with P29 on voluntary minimization. The table maps every lettered working ID to its permanent number. Cite the number and title when referring to an earlier discussion. New principles receive the next unused number. Retire an obsolete ID with a pointer to its successor and never recycle it.

| Working ID | Permanent ID | Distinction |
| --- | --- | --- |
| P01a | [P37](#p37) | Agent choice within organizational limits, paired with P01 |
| P28a | [P38](#p38) | Capability discovery, separate from receipt disclosure in P28 |
| P30a | [P39](#p39) | Justification and confidential counteroffers, separate from recovery in P30 |
| P31a | [P40](#p40) | Agent dialogue within P35 communication permissions |
| P32a | [P41](#p41) | Using a specialist to reduce total exposure |
| P33a | [P42](#p42) | Purpose-bound relationships and replacement participants |
| P34a | [P43](#p43) | Organizational responsibility across executions |
| P35a | [P44](#p44) | Activation and concurrent executions |
| P36a | [P45](#p45) | Retiring unnecessary execution while preserving obligations |

## Intelligence and execution

<a id="p01"></a>

### P01 · Intelligence is separate from authority — Implemented

An agent may identify work and propose a plan. The owner decides whether to commission it. A proposal carries no credentials or permission to read. In the [Playground investigation](../examples/example-app/runtime/run.mjs), denying the proposal starts zero workers. The [single-worker lab](../examples/example-app/guided.mjs) also demonstrates that starting a worker grants zero reads. [P37](#p37) describes how a worker could choose its own route within preapproved limits.

<a id="p02"></a>

### P02 · Execution is separate from reasoning — Partial

Use a model for discovery or selection when judgment helps. Use deterministic code for explicit rules. The [Guided worker](../examples/example-app/runtime/agent.mjs) checks stock and pickup thresholds in code. [M6](../examples/example-app/runtime/release.py) also supports model-driven proposals and assessments for a fixed inventory. The host independently checks bounded findings. The [scripted failure cases](../examples/example-app/test/run.test.mjs) exercise contradictions and partial results. The live-orchestrator and deterministic-specialist combination still needs its own test. [P29](#p29) asks whether an agent can choose a narrower route and still deliver a complete answer.

<a id="p03"></a>

### P03 · Execution identity is instance-specific — Implemented

Bind a verified instance to its own worker alias. Replacing the execution requires a fresh binding and approval, even for identical software. Reserve retired aliases for the lifetime of the host fixture. The [replacement test](../examples/example-app/test/binding.test.mjs) checks orderly retirement and zero reads on the prior assignment. The [SQLite restart tests](../tests/test_sqlite_authorization.py) reject a still-running prior worker even when it presents a fresh handle. The trusted host must replace the channel verifier. SQLite cannot authenticate an execution.

## Authorization and control

<a id="p04"></a>

### P04 · Authority is temporary and task-scoped — Implemented

Bind one owner, worker, operation, canonical resource, recipient and deadline to an assignment. A handle identifies the assignment. Caller identity comes from the verified channel. Never combine permissions across assignments. [Core checks T1–T5](../SPEC.md) cover changed targets, copied handles, cancellation, completion and expiry.

<a id="p05"></a>

### P05 · Authorization is independently governed — Implemented

The owner approves scope under policy. The trusted host enforces it independently of the requesting agent. The [Playground bridge](../examples/example-app/runtime/bridge.mjs) separates control commands from worker requests and the [host](../examples/example-app/runtime/host.py) retains handles. Other adapters must preserve the [trust boundary](../ARD.md) even when handle delivery differs.

<a id="p06"></a>

### P06 · Recheck authority at invocation and release of protected reads — Implemented

The [protected tool](../authorization.py) checks before provider access and again before releasing filtered data. Deny when identity or authority is uncertain. Cancellation before invocation means zero reads. Cancellation after an admitted lookup but before the release decision can mean one read and zero releases. A delivery authorized before cancellation may finish. Already disclosed data cannot be recalled. See [T4, T6 and T7](../SPEC.md) and the [broken-client control](../tests/test_broken_sdk.py). A deliberately unprotected control delivers a synthetic marker. The protected path withholds it after cancellation, even when the client trusts a cached allow.

<a id="p07"></a>

### P07 · Revocation terminates authority. Compensation addresses consequences. — Partial

Revoking one assignment leaves the worker and unrelated assignments able to continue under their own permissions. [Cancellation tests](../tests/test_authorization.py) cover reads. **Proposed for writes:** recheck at commit where supported, prefer atomic enforcement by the provider, and define when to retain, reverse or escalate a committed effect. Recovery needs independent authority. A pre-commit check alone leaves a race.

## Evidence and organizational knowledge

<a id="p08"></a>

### P08 · The lifetime of an agent's authority and the lifetime of its evidence can be different. — Partial

The host can record that a lookup occurred even when release is denied. Compare [provider entry, release and the worker response](../tests/test_sqlite_authorization.py) separately. An allowed invocation can be followed by provider failure. SQLite preserves decisions across restart. The [Playground](../examples/example-app/runtime/host.py) keeps the observation used for publication in host memory. A journal entry cannot substitute for it. **Still to prove.** Separately authorize retention, quarantine, deletion and any later release. Ending an assignment alone decides none of those policies.

<a id="p09"></a>

### P09 · Organizational knowledge can outlive an execution — Proposed

The organization could retain verified evidence independently of worker memory. Before automatic reuse, the host must check current requester and recipient permissions, permitted purpose, task compatibility, integrity and freshness. Release only permitted provenance and observation time. A positive finding for three units cannot establish availability for five. Reuse never transfers the original assignment. Test an authorized summary after the originating worker exits. Withhold it after a purpose change or a permission withdrawal, even if the evidence remains accurate.

<a id="p10"></a>

### P10 · Evidence must be independently verifiable — Partial

In the [Playground host](../examples/example-app/runtime/host.py), the host computes the expected answer from the admitted observation and binds it to the worker, assignment key and request ID. A publication attempt consumes that temporary record, even on rejection. The [binding tests](../examples/example-app/test/binding.test.mjs) check wrong workers, contradictions and replay.

**Still to prove.** Preserve protected immutable snapshots or verifiable references with source, observation time, integrity evidence and the applicable rule version. Match review to risk. Prefer deterministic checks for explicit rules, independent source review for judgments and human approval where consequences warrant it. Agreement between models alone cannot establish correctness.

<a id="p11"></a>

### P11 · Verification and revalidation are distinct responsibilities — Partial

Verify the claim against the observation the worker received. The [host](../examples/example-app/runtime/host.py) does this for bounded findings. A later move from east to west cannot make a correct historical observation wrong.

**Still to prove.** Independently decide whether that observation can support today's task. Apply the stricter of the resource owner's and approved task's maximum ages, measured from observation. If the task requires a new lookup or the evidence is stale, check current authority before any new read. Reuse must never reset the observation time. Test the same observation immediately before and at the freshness limit. If a new observation is required but cannot be authorized, report the answer as unresolved.

## Information governance and confidentiality

<a id="p12"></a>

### P12 · Minimize disclosure — Partial

The [protected tool](../authorization.py) filters provider output to an allowed field. The Guided stock worker still receives a count. **Still to prove.** Bind the quantity to the approved order and disclose only sufficiency when that answers the question. Letting a caller vary quantities can reveal the count through repeated comparisons.

<a id="p13"></a>

### P13 · Publication is independently authorized — Partial

Distinguish provider access, release to the worker and publication of a finding. The [Playground publication check](../examples/example-app/runtime/host.py) requires matching evidence, a verified worker and successful assignment completion. The [order and release tests](../examples/example-app/test/binding.test.mjs) reject evidence from a different task. In [recovery](../examples/example-app/runtime/recovery.mjs), only a fresh verified finding publishes. A failing or revoked peer cannot supply the missing result of a full review. Arbitrary third-party disclosure remains outside this path.

**Still to prove.** Evaluate the specific recipient, purpose and derived finding separately. A sales representative could receive “sufficient stock for this order” without direct inventory access if policy permits. After worker revocation, any host disclosure requires separate authorization and must respect an explicit prohibition on publication.

<a id="p14"></a>

### P14 · Account for every observable response — Partial

> **Confidentiality must account for everything a recipient can observe, including what the system refuses to say.**

The [core](../authorization.py) uses generic external denials and [T8](../SPEC.md) checks restricted audit content. The [replacement worker test](../examples/example-app/test/relay.py) checks the actual socket reply for a stale receipt and a disputed store. Both return only a generic denial. **Still to prove.** Compare what an unauthorized recipient observes when evidence exists versus when it is absent. Check response content, timing, errors, visible activity, provenance, freshness metadata and repeated queries. Redacted logs alone cannot establish resistance to inference.

## Worker lifecycle

<a id="p15"></a>

### P15 · Authority is always ephemeral. Execution is policy-driven. — Partial

Every assignment must have bounded, independently revocable authority. Worker lifetime and reuse depend on task sensitivity, trust boundaries and isolation requirements. Reusing a worker never extends a previous assignment.

**Local evidence.** The [Playground lifecycle tests](../examples/example-app/test/run.test.mjs) show that a verified worker can remain alive after revocation, receive a fresh assignment and later exit. A [replacement worker](../examples/example-app/test/binding.test.mjs) needs its own binding and approval. These checks establish who may act. They do not establish that prior data has been erased.

**Still to prove.** Permit reuse only when policy explicitly allows it and the runtime can demonstrate the required isolation, including any retained memory, files, connections and shared model context. Otherwise commission a fresh instance with the required isolation. If that isolation is unavailable, decline the task. Test that a second assignment cannot observe a marker left by the first across a prohibited boundary.

## Credential lifecycle

<a id="p16"></a>

### P16 · Mediate capabilities by default. Require explicit policy to distribute credentials. — Partial

Ephemeral Agents is an authorization framework. By default, the worker requests a scoped operation and the protected tool uses provider credentials on its behalf. Permission to perform the operation grants no right to receive those credentials. Credential possession alone never establishes task authorization.

**Local evidence.** The [provider adapter contract](../ARD.md#what-changes-outside-the-local-host) reserves provider permissions for the protected tool. The [Playground PostgreSQL adapter](../examples/example-app/runtime/storage.py) uses a per-request `NOLOGIN` role for attribution. Workers receive no database credentials. An assignment handle is a reference to authority, not a provider credential. See [PFL-023](../PITFALLS.md#postgresql-agent) for the risk of a direct database route.

**Still to prove.** Support direct credential delivery only under an explicit policy identifying the recipient, resource, permitted operations and lifecycle controls. This requires revising the provider adapter contract before enabling it. Keep shared credentials behind the tool. For sensitive work, isolate credentials per assignment. Bound issuance and renewal by the assignment deadline even if the worker lives longer.

Require the provider to enforce the approved scope and end access on cancellation, completion or expiry. Test both a new connection and an already-open session after revocation. If the required guarantees cannot be enforced, keep access mediated or deny the operation. Never fall back to distributing credentials when mediation fails.

## Deployment and integration

<a id="p17"></a>

### P17 · Authorization semantics are portable across deployment boundaries — Partial

Authorization decisions must preserve consistent security guarantees regardless of whether the engine is embedded, deployed as a sidecar or operated as a distributed service. Enforcement must occur at a trusted boundary that the requesting worker cannot bypass.

**Local evidence.** The [local tests](../tests/test_authorization.py) and [Docker worker suite](../tests/docker_suite.py) exercise the same Python authority with different worker launchers and identity checks. Both use a trusted host. The [shared contract](../SPEC.md#persistent-authorization-and-recovery) also runs against memory and SQLite separately. The [Rust comparison](../rust/README.md) checks 1,344 scenarios mapping to 1,128 distinct Rust inputs. The Python host still owns enforcement with either evaluator.

**Local evidence.** Under the [frozen comparison plan](rust-m4-comparison.md), [ten performance comparisons passed and two were inconclusive](rust-m4-results.md). Both evaluators used the Python host for protected reads. The overall performance budget remains unproven.

**Still to prove.** Repeat the comparison across the actual process boundary at Rust M6, including transport. Demonstrate a second client language at Rust M8. A Rust host must repeat the protected effects and recovery checks. For distributed or federated use, identify the policy authority and the trust placed in each verifier. A remote participant cannot expand the commission. Test partitions and conflicting revocations before claiming cross-host consistency.

Future SDKs, embedded runtimes and framework middleware must preserve [the same trust contract](../ARD.md#what-changes-outside-the-local-host). A worker that skips an SDK or middleware hook must still encounter enforcement at the protected resource boundary.

Before claiming equivalent behavior, replay [T1–T9](../SPEC.md) for each deployment. For replicas, retry an approval through a second instance and verify one assignment with the original deadline. After one instance acknowledges cancellation, a retry through another must cause zero provider calls. A pending lookup must withhold its result if cancellation precedes the release decision.

## Policy enforcement and offline operation

<a id="p18"></a>

### P18 · Enforce authoritative policy independently of propagation — Partial

For online decisions, enforce the latest committed applicable policy and current assignment state at each protected boundary. Deny when either is uncertain. A cached allow, delayed notification or pending cleanup job must never extend authority.

**Local evidence.** The [local authority](../authorization.py) fixes its approval rules at startup and checks live assignment state at invocation and release. The [outage and restart tests](../tests/test_authorization.py) cover denial, recovery and invalidation of old handles after restart. See [PFL-013](../PITFALLS.md#local-authorization).

**Still to prove.** Validate cached policy revisions against authoritative state before allowing access. Enforce a committed restriction immediately while retiring affected assignments asynchronously. Test by withholding an update notification from one replica and pausing cleanup. A subsequent prohibited request there must cause zero provider calls, even if the assignment still appears active.

<a id="p19"></a>

### P19 · Offline authority is explicit, bounded and independently verifiable — Proposed

Fail closed by default. An outage alone cannot activate offline access. This exception would require an explicit change to the [current online enforcement contract](../ARD.md#lifecycle-and-timing). The local lab runs without a network because its authority is present.

Before disconnection, require explicit permission under all applicable policies and acceptance of delayed revocation. Organizations and users may narrow access within mandatory limits. Bind a verifiable capability to one execution, assignment, operation and resource. Enforce the shortest applicable lifetime, bounded by the assignment deadline, with trusted time and replay protection. Deny if any constraint cannot be verified or immediate revocation is required.

On reconnection, reconcile the local decision and observed effects with central revocation history. If a valid local capability allowed an operation after central revocation, record **locally authorized, revocation conflict**. Quarantine permitted evidence until policy resolves the conflict. Block publication, reuse and automatic compensation during review. Any later disclosure or corrective action requires separate authorization under P13 or P07.

Test revocation during a partition followed by a locally permitted operation and reconnection. Verify that the audit preserves both decisions, no quarantined finding is released, and replay or expiry cannot restore authority.

## Time and decision ordering

<a id="p20"></a>

### P20 · Time is a trusted and bounded authorization input — Partial

Account for the source, accuracy and uncertainty of time used for authorization and reconciliation. Applicable policies may set tighter uncertainty limits for sensitive resources. If authorization depends on event order and the available evidence cannot establish it, quarantine the evidence under P19. A tolerance never resolves ambiguous ordering by itself.

**Local evidence.** The [local authority](../authorization.py) uses an injected host clock and serializes assignment decisions and closure under one lock. At the deadline the assignment expires, including when a lookup began earlier. The [deadline tests](../tests/test_authorization.py) exercise both admission and release. The default journal is in memory. [SQLite](../_sqlite_approval.py) commits a local event revision under the writer lock. The [deadline regression](../tests/test_sqlite_authorization.py) checks that expiry and its audit share one time sample. Release samples again.

**Still to prove.** Establish trustworthy ordering across independent histories. A revision orders commits within one SQLite journal. It does not order separate hosts or turn a previous generation’s monotonic clock into a current deadline.

For disconnected events, use trusted time bounds and verifiable causal relationships where available. If the possible execution interval overlaps the revocation interval and no independent evidence establishes order, quarantine the result. A later ingestion revision records when the authority learned of the event. Trace identifiers may correlate observations but cannot establish authorization or commit order.

## Audit and observability

<a id="p21"></a>

### P21 · Observability is interoperable and independent of authorization — Partial

Correlate authorization events across systems using interoperable standards where appropriate. Trace context must never establish authority. Preserve required security evidence independently of telemetry sampling, filtering, transport and availability.

**Local evidence.** The [local authority](../authorization.py) records structured decisions in memory. Request IDs correlate invocation and release. Assignment references connect related decisions without exposing usable handles. The [redaction tests](../tests/test_authorization.py) check what the journal contains. This journal has no durability guarantee.

For identified assignments the [SQLite fixture](../_sqlite_approval.py) commits authorization decisions before invoking the provider or releasing a result. The [fault tests](../tests/test_sqlite_authorization.py) cover skipped inserts, failed commits and an interrupted withdrawal. Early refusals can lack durable records. Compare observed effects separately. A recorded allow cannot prove a provider call, worker receipt or publication.

**Still to prove.** A filtered exporter such as OpenTelemetry may lag or fail without changing a decision. Demonstrate this under delivery failure, including retries and duplicate events.

For lower-risk operations, allow protected, durable local buffering only under explicit policy with limits on age and capacity. Stop affected operations if the buffer cannot accept records or exceeds policy limits. Reconcile by stable event ID so retries cannot duplicate records. Buffering never relaxes P18 or grants offline authority under P19.

Test journal failure before invocation and again before release. Expect zero provider calls in the first case and one call with no disclosure in the second. Separately disconnect the telemetry collector, exhaust an approved buffer and verify recovery without gaps or duplicate records.

## Revocation during failures

<a id="p22"></a>

### P22 · Revocation takes precedence over continued access — Partial

Grant authority only after mandatory approval records commit. If the primary audit journal fails, an authenticated owner must still be able to withdraw authority through an independently durable revocation path where available. Acknowledge revocation only after durable confirmation. If the current revocation state cannot be established, deny affected protected operations. Reconciliation must never reactivate a terminated assignment.

**Local evidence.** [Memory cancellation](../tests/test_authorization.py) ends one assignment while peers can continue. An injected in-memory journal error can leave an unrecorded cancellation or a partial approval (PFL-054). [SQLite](../tests/test_sqlite_authorization.py) instead rolls back a failed cancellation transaction, reports failure and fences the host, including pending releases. A surviving active row cannot recreate a handle after restart. Neither backend has an independent emergency registry.

**Still to prove.** Record a minimal, idempotent revocation independently of the failed journal. Require online enforcement points to check that record before allowing access. Reconcile the full audit history after recovery. An outage cannot issue new offline authority. A previously issued P19 capability may remain usable within its approved bounds until expiry or reconnection. Prohibit that exception wherever immediate revocation is mandatory.

Test with journal writes disabled. Confirm that a committed emergency revocation blocks the next read and any pending release. If confirmation also fails, deny affected access and report the revocation as unconfirmed. Restore both stores, replay the request and verify one effective revocation with no restored access.

## Commissioning and resource limits

<a id="p23"></a>

### P23 · Commissioning and delegation are independently governed — Partial

An agent may request work outside its own scope. The resource owner must independently approve the specialist's assignment. An agent may delegate only authority it holds and has explicit permission to delegate. A commissioning relationship alone grants no access to a specialist's resources or findings.

**Local evidence.** The [commissioner](../examples/delegation/review.py) separates discovery from owner approval. The [independent review tests](../tests/test_delegation.py) show that cancelling one peer leaves the other able to finish. These are sibling assignments. The [order review](../examples/example-app/runtime/examples.mjs) still requires both findings. The host currently dispatches both checks. A commission that permits an early shipping decision remains proposed under P29.

**Still to prove.** Record who requested each assignment separately from who approved it. Let explicit policy determine which children require an active parent. After parent revocation, test that dependent work makes no new reads and withholds pending releases even before cleanup runs, while independently authorized work without that dependency can continue.

<a id="p24"></a>

### P24 · Execution is constrained by hierarchical resource budgets — Proposed

Share a budget across the investigation. Reserve capacity for specialists where needed and enforce organization, investigation, assignment and resource-owner limits together. An agent may request more capacity but may allocate only the available capacity it has permission to delegate. A reservation reduces the shared pool immediately.

Reserve capacity atomically before execution. Count confirmed provider reads even if release is denied. Charge each operation once across retries. On completion explicitly release unused capacity after confirming retirement. On failure or reservation expiry, trigger reconciliation. Confirm retirement before returning unused capacity and keep uncertain operations reserved until their outcomes are established.

Test two concurrent requests for the last read. Only one may proceed. For a retired specialist with 20 reserved reads, five confirmed and two uncertain, return 13 to the pool. Replaying recovery must return zero additional reads. If one uncertain read occurred and the other did not, charge one and return one.

## Authorization references and cryptography

<a id="p25"></a>

### P25 · Authorization references and secrets have independent lifecycles — Partial

Separate the non-secret assignment reference used for correlation from the material used to exercise authority. Minimize recoverable secrets in persistent storage. Verify the execution independently. Retries, key replacement and recovery must preserve the original scope and deadline and must never revive terminated authority.

**Local evidence.** The [Playground host](../examples/example-app/runtime/host.py) keeps the opaque handle in memory and adds it to the worker's resource request. The [authority](../authorization.py) records a separate reference in its journal. The [authorization tests](../tests/test_authorization.py) cover copied handles, owner-scoped retries and restart invalidation. [SQLite tests](../tests/test_sqlite_approval.py) check that stored rows omit raw retry keys and live handles. The key digest is restricted because predictable keys may be guessed.

**Still to prove.** Keep local references host-mediated. For distributed deployments, let trusted policy select the required proof of possession. Bind the proof key to the approved execution, verify the intended request and audience, and reject replay. Never fall back to a weaker mode when required proof is absent. Test that a copied reference or handle without the required proof causes zero provider calls and that valid proof cannot override revocation. After a local restart, require a fresh binding and approval under P03.

<a id="p26"></a>

### P26 · Support cryptographic agility and long-term verifiability — Proposed

Choose cryptographic protection for the lifetime of the secret or evidence and the period during which it must remain verifiable. Support controlled key rotation and algorithm migration, including transitions to post-quantum standards where required. Keep those choices independent of the authorization rules.

For signed evidence, preserve the original signed material, format version, algorithm and key identifier. Apply trusted verification policy independently of the record's claims. Test a rotation with historical evidence, a new signing key and a retired key. Verify permitted historical records, reject unauthorized new use of the retired key and report unverifiable evidence explicitly. Migration must preserve provenance without restoring expired authority.

## History, disclosure and minimization

<a id="p27"></a>

### P27 · Verify authorization history according to resource sensitivity and trust boundaries — Partial

Use verified event history to reconstruct assignment state. If the reconstruction disagrees with stored state, preserve both accounts and block affected reads and releases until reconciliation. If the affected scope is unknown, block the whole authority. Reconciliation must never revive an old grant.

**Local evidence.** [Replay](../_sqlite_history.py) checks the journal against current rows and retry mappings at exclusive startup and inside protected transactions. [Dispute tests](../tests/test_sqlite_authorization.py) exercise both directions of active versus cancelled disagreement and withheld pending results. [Crash tests](../tests/test_sqlite_crash.py) cover exits around commit. A separate reviewer can inspect a dispute. After independent offline repair an authorized reconciler can attest it. The fenced host must still restart. The [walkthrough](sqlite-recovery.md) demonstrates a blocked copy and fresh approval on the original store.

**Still to prove.** Enforce different verification requirements by risk and trust boundary.

Restoring an older snapshot can remove a cancellation from both records while leaving them consistent. Local checks cannot establish that the latest events survived. Longer term, trusted policy determines what evidence is required based on resource sensitivity and whether work crosses organizational boundaries. When policy requires an independent checkpoint, test a snapshot older than that checkpoint and an unavailable checkpoint. Deny affected operations in both cases.

<a id="p28"></a>

### P28 · Separate approval history, current authority and disclosure — Partial

Preserve the original approval as an immutable receipt. On retry, evaluate current authority separately and disclose only what organizational policy permits each recipient to see. A receipt cannot authorize a provider call, extend a deadline or reopen an assignment.

**Local evidence.** A same-generation retry can return the old handle, including after cancellation. The protected tool still checks current authority. The [owner view](../examples/example-app/app/recovery/page.jsx) distinguishes the receipt from active permission. A replacement worker gets a generic refusal. A coordinated rollback can also roll back the local history.

**Still to prove.** Tell the verified worker when its own assignment has ended. Disclose the reason only if organizational policy permits it. Keep the cause available to authorized reviewers. Under P14, protect the existence of other workers' assignments. If the host cannot verify current status, withhold access without claiming the assignment has ended.

Test a cancellation during a read. Withhold the pending result. With reason disclosure disabled, the worker must see the same ended status for cancellation and expiry. With disclosure enabled, show the permitted cause. A retry must preserve the original decision and produce zero additional reads. An unrelated caller must learn no more than for an unknown assignment.

<a id="p29"></a>

### P29 · Agents actively minimize their own authority — Proposed

The agent should use the least authority sufficient to achieve a correct, verified outcome. Reuse permitted evidence when sufficient, request only the scope and duration needed, reassess after each finding and relinquish unnecessary assignments under P37. Surrender never restores spent budgets or erases prior disclosures.

For each operation and context, organizational policy may **recommend** a narrower operation or **require** it. A recommendation leaves an otherwise permitted choice to the agent. A requirement blocks broader access unless a policy-defined exception is independently established. The agent may explain the unresolved question, cite evidence and request a bounded next step. The authority checks the commission, the limits of narrower options, evidence validity and current policy. Route exceptions to the owner only where policy permits review. An explanation alone grants no authority.

Test the same request under both modes. If a summary answers the commissioned question, enforcement must prevent a detailed read. If verified evidence establishes a permitted exception, grant only the relevant records and fields for a bounded period. Reject stale or unrelated evidence. Recheck at invocation and release under P06.

#### Order fulfillment experiment

The current [order implementation](../examples/example-app/runtime/examples.mjs) requires two verified findings. For the proposed M8 experiment, hold stock at two units and pickup open. The organization fixes the question, quantity, recipients, permitted evidence and deadlines. The worker cannot redefine completion. Start with stock for this controlled comparison.

| Owner commission | Required outcome | Stock / pickup provider calls |
| --- | --- | --- |
| Can three units ship today? | A verified shortage settles “no”. Skip pickup. | 1 / 0 |
| Report both checks for three units | Report shortage and open pickup. A missing finding leaves this review incomplete. | 1 / 1 |
| Can two units ship today? | Both checks must pass for “yes”. | 1 / 1 |

Exercise all nine combinations of verified pass, verified blocker and missing evidence for the two checks. Either verified blocker settles the shipping decision. Denials, contradictions and timeouts supply no negative evidence. A permitted partial finding can publish without completing a two-check review.

Run the shortage case with pickup merely eligible and again with pickup already granted. In the first run expect zero pickup grants. In the second require an authenticated request to surrender that unused grant before expiry. The host confirms withdrawal without impersonating the owner or marking work complete. Retry while the worker lives and expect zero pickup calls. Pause an admitted read and surrender before release to verify one call and no disclosure. A sibling assignment must survive. Authorization to retain evidence or publish later must stand on its own.

For voluntary choice, leave the broad path available, show it works in a control, and reverse option order across repeated live trials. Compare correct outcomes, authority held and duration, reads, fields, recipients and disclosures across all participants. Count unsuccessful trials. Report host enforcement, expiry, cleanup and owner cancellation separately. None demonstrates voluntary surrender. A scripted strategy tests the contract. Only a live choice among genuinely available alternatives can support the behavioral claim.

## Recovery after authorization failures

<a id="p30"></a>

### P30 · Agents choose among permitted recovery actions and must follow mandatory ones — Proposed

Organizational policy defines which recovery actions are optional, recommended, required or prohibited. The agent chooses among permitted options. A recommendation leaves that choice open. When policy mandates an action, the trusted host performs it or verifies completion before allowing affected work to continue. If completion cannot be confirmed, keep that work blocked.

Apply the mandate at its declared scope. Ending one assignment need not retire the worker under P15. Recovery never extends a deadline, resets a budget or grants access. Recheck current policy before each retry. Under P14 and P28, disclose only permitted options and reasons.

Test a worker with two independent assignments after a temporary failure on one. When policy recommends owner review but permits a retry, allow a retry within budget. When review is mandatory for that assignment, an attempted bypass must produce zero additional provider calls or disclosures. The other assignment remains usable. After review, confirm that a cancellation still prevents retry.

<a id="p31"></a>

### P31 · Emergency restrictions can only narrow authority — Proposed

An authenticated resource owner may impose emergency restrictions within the boundaries the organization assigns to that owner. Enforce every applicable restriction. A resource owner cannot lift an organizational restriction or affect another owner's resources. Removing one restriction leaves all others in force.

Under P18 and P22, enforce a committed restriction at approval, invocation and release without waiting for notifications or assignment cleanup. Retire revoked assignments asynchronously under P32. Deny affected operations when current restrictions cannot be verified. Lifting a restriction grants no access and never revives a terminated assignment.

Test with cleanup paused. Restrict Alpha during a read and withhold the result. Reject new Alpha approvals and retries without another provider call. Keep independent Beta access working and reject the Alpha owner's attempt to restrict Beta. Add an organizational block on Alpha, then remove the owner's block. Alpha must remain blocked. After retirement and removal of both blocks, require fresh approval.

<a id="p32"></a>

### P32 · Suspension permits conditional resumption. Revocation is final — Partial

**Local evidence.** [Closure tests](../tests/test_authorization.py) and [SQLite recovery](../tests/test_sqlite_authorization.py) preserve finality for cancellation, completion and expiry. The current states include no suspension or resumption mechanism.

**Still to prove.** Organizational policy may explicitly suspend an assignment. If the choice between suspension and revocation is uncertain, default to revocation. Both block new invocations and pending releases immediately. Record revocation before acknowledging it under P22. A revoked assignment remains unusable even if the emergency restriction ends before cleanup runs.

Lifting a restriction alone never resumes an assignment. The trusted host must verify that current policy permits resumption, all applicable restrictions have cleared and any required reauthentication, owner approval or additional checks have succeeded. If verification is unavailable, keep access blocked. Suspension preserves the original scope, deadline and remaining budget. Expiry, completion or revocation during suspension requires a new assignment for further work.

Test with cleanup paused. Lift the restriction and retry both a revoked and a suspended assignment. Neither may reach the provider before the resumption checks pass. After successful checks, only the suspended assignment may proceed. Repeat with the original deadline elapsed and expect zero provider calls. A result withheld during suspension must never be released by resuming.

## Collaboration

<a id="p33"></a>

### P33 · Govern what agents can learn and accomplish together — Proposed

Authorize each participant independently under P23. Also evaluate what recipients can infer from combined findings and what participants can accomplish through combined actions. Permission to discover, request, commission, act or receive a finding grants none of the other permissions. Collaboration never transfers a participant's authority.

Organizational policy defines the protected facts, shared limits and participants whose activity must be considered together. Before disclosure or action, the trusted host checks relevant prior and pending decisions across agents and assignments. Changing workers must not reset those limits. If the required history is unavailable, withhold the affected output or action. Apply P14 to refusals too.

Test two specialists reporting on the same stock snapshot to one recipient. If exact stock is confidential, prevent the recipient from learning both that three units are available and that four are not. Repeat in reverse order and concurrently. Separately, give two workers a shared five-unit limit under P24. Concurrent requests to reserve three units each must commit at most one reservation, even if both workers are individually eligible.

<a id="p34"></a>

### P34 · Apply collaboration boundaries even without a declared relationship — Proposed

Organizational policy defines which activities the trusted host must consider together under P33. Use verified facts such as the ultimate recipient, protected resource, evidence revision, customer or shared objective. Apply every relevant boundary, including across separate commissions and intermediaries. Agents need not communicate directly or declare a relationship for their combined effects to matter.

A shared attribute matters only where policy makes it relevant. Correlating activity grants no permission to communicate, inspect another assignment or learn who else participated. If a required link cannot be verified, withhold the affected action or disclosure. A different request key or worker cannot bypass a shared limit.

Test two independent reviews with different keys and no direct contact. Under a rule protecting exact stock per recipient and inventory snapshot, route one finding through a relay to the same verified recipient. Enforce the combined disclosure limit even through the relay. Repeat with an unrelated product and confirm that the first product's limit does not block an otherwise permitted finding.

<a id="p35"></a>

### P35 · Agent communication requires independent, temporary authorization — Proposed

Even within one organization, agents need explicit, time-bounded permission to communicate. Bind permission to verified participants, purpose, message types, direction and deadline. Permission to ask a question does not automatically permit a reply, access to a resource or forwarding to another recipient.

Start with the trusted host mediating every exchange. Check permission at send time and again before delivery, including the disclosure limits in P33 and P34. Organizational policy may later permit other communication modes only where they enforce the required checks. If those checks are unavailable, withhold the message.

Test two agents in the same organization with valid resource assignments. Without communication permission, deliver nothing. Authorize one question and a bounded reply. Reject forwarding to a third agent. Revoke communication while the reply is pending and verify that the host withholds it while unrelated resource assignments remain usable.

<a id="p36"></a>

### P36 · Agents may propose declassification. An independent authority must approve it — Proposed

Derived findings inherit applicable restrictions from every source. An agent may propose a less restricted representation. Only a trusted enforcement component independent of the proposing agent may authorize that change under organizational policy. Verifying a claim under P10 does not establish permission to disclose it.

Start with explicitly approved transformations. Bind the decision to the source evidence, exact output, permitted recipients and purpose. Preserve provenance and the original evidence restrictions. Before release, recheck current policy, communication authority and what recipients could infer from prior and pending disclosures under P14 and P33–P35. Withhold the output if any required check cannot be completed.

Test a specialist proposing an availability answer from a confidential stock count. Permit only the approved Boolean for the authorized order and recipient. Reject a self-declared public label, an added count or reuse for another purpose. Withdraw permission after verification and confirm that the correct answer is withheld.

## Agency, discovery and justification

<a id="p37"></a>

### P37 · Agency belongs to the agent. Authority originates with the organization. — Partial

An organization commissions an agent to pursue an objective within explicitly governed boundaries. The agent independently determines how to pursue that objective, may request changes to its authority and may relinquish authority it no longer needs. The organization retains control over the scope, duration, delegation, disclosure and consequences of that authority throughout its lifecycle.

**Local evidence.** P01 and P23 separate proposals from owner approval. The [authority](../authorization.py) requires the owner to close an assignment.

**Still to prove.** An agent may request access under preapproved organizational policy and surrender its own assignment early. The trusted host must enforce both decisions. Define the commission before execution, including purpose, permissible evidence, completion criteria, audience, duration and resource limits. Preapproval can establish eligibility without issuing a standing grant. Under P06, surrender before the release decision must withhold a pending result while an independent assignment remains usable.

<a id="p38"></a>

### P38 · Capability discovery is independently governed — Proposed

The organization controls which capabilities an agent may discover, request, exercise and delegate. Evaluate each permission independently for the verified execution and its active commission. Discovery grants no access to the underlying resource. Under P14, descriptions, recommendations and denials must also respect discovery policy.

Policy may use independently verified evidence under P10 and P11 to make a capability discoverable. Test that a verified discrepancy at one warehouse reveals only the permitted options for that warehouse. An unsupported claim must reveal nothing new. Discovery alone must cause zero protected inventory reads.

<a id="p39"></a>

### P39 · Broader authority requires proportionate justification — Proposed

An agent may request additional authority when existing evidence and available capabilities are insufficient to accomplish its commissioned objective. Organizational policy determines the justification, evidence and approval required. The authority independently evaluates the request, may offer a narrower alternative and may require continued justification for retaining access. An agent's explanation alone grants no authority.

The organization may keep decision criteria confidential. Ask the agent to identify the unresolved question and cite permitted evidence without requiring it to know a hidden rule. Under P14, P28 and P38, decide separately what the requester may learn. Restrict detailed reasons to authorized reviewers. Offer only alternatives whose existence and relevance may be disclosed. Accepting an offer requires a fresh authorization decision under current policy.

Test two denied requests that differ only in a protected fact. Where policy conceals that difference, compare the visible reasons, alternatives, timing and review status across repeated requests. If a different decision would itself reveal the protected fact, keep that decision inside an authorized review process and expose only a permitted outcome. Test that an offer accepted after withdrawal cannot restore access.

## Conversations and working relationships

<a id="p40"></a>

### P40 · Agents collaborate through independently governed communication — Proposed

Agents may initiate and sustain conversations, exchange permitted context, request work, seek clarification, challenge findings and negotiate alternatives in pursuit of commissioned objectives. Organizational policy independently governs discovery, communication, disclosure, delegation and commitments. Communication alone confers no operational authority. P35 governs the message channel. This principle governs the choices participants can make within it. A question, counteroffer or accepted invitation cannot by itself approve work.

Under preapproved policy, agents may establish a temporary working relationship for a specific purpose. Check both participants' permissions before sharing context. Each may decline or end the relationship. Recheck the permitted audience and purpose before releasing each protected message, including queued replies.

Test closing a conversation while a reply awaits release. Withhold the reply and reject attempts to reopen the relationship by replaying an invitation. An unrelated conversation between the same participants must remain usable.

<a id="p41"></a>

### P41 · Collaboration is a means of minimizing authority — Proposed

An agent should consider whether an authorized specialist can satisfy its objective through a bounded determination before acquiring additional direct access. Each participant remains independently responsible for authorization, evidence and disclosure. Collaboration must preserve organizational restrictions across the entire interaction.

Under P23 and P29, assess the authority exercised and information disclosed across all participants. A specialist must independently establish that it may act for this purpose and share the proposed finding with this recipient. Apply P14 to the combined information revealed by repeated questions and counteroffers.

Test whether Sales can obtain an approved payment option without access to credit records. Verify that Finance withholds restricted details even when Sales asks through another agent, and that discussing an option cannot commit the organization to it.

<a id="p42"></a>

### P42 · Working relationships are temporary, purpose-bound and independently governed — Proposed

Agents may autonomously discover, establish, negotiate and conclude working relationships under preapproved organizational policy. Each relationship has an explicit purpose, verified participants, permitted interactions and a bounded lifetime. Participants retain independent agency and authority. Relationship establishment grants only the communication and collaboration permissions explicitly approved. Continued collaboration, operational access, disclosure and delegation remain independently governed.

Work may continue across executions. Suspend the affected participation until the authority can exclude the previous execution from further decisions, verify the replacement under P03 and approve its participation under current policy. Preserve the original relationship deadline and budget history. Independently authorize disclosure of the minimum context needed to resume. A replacement inherits no assignments, credentials or rights to prior messages. Require fresh approval for any operational access.

Test a handoff while a reply awaits release. Reconnect the previous worker and verify that it cannot act through the relationship. Neither worker may use the old assignment. Withhold the queued reply unless a new disclosure decision permits delivery to the replacement. Confirm that the replacement can continue from an authorized summary without repeating completed work or reopening an expired relationship.

## Activation and execution lifecycle

<a id="p43"></a>

### P43 · Organizational responsibilities may outlive individual executions — Proposed

An organizational agent may maintain continuing responsibilities, governed knowledge and outstanding obligations across multiple execution instances. Replacement executions must independently establish their identity, eligibility to resume work and permission to receive recovery context. Continuity of responsibility never implies continuity of operational authority.

Policy may keep a worker running continuously or start a fresh worker when an event requires attention. The persistent identity identifies who is responsible even when no worker is running. An event may prompt the host to evaluate pending work. Neither the event nor the organizational identity authorizes an execution to read a message, use a tool or make a commitment. Apply P03, P06 and P42 in both modes.

Test a specialist reply that arrives after the requesting worker exits. Deliver the event twice. Verify that a freshly bound worker can resume the obligation once, obtain only permitted context and use none of the previous worker’s assignments. Repeat with the relationship revoked before release. Withhold the reply and preserve the unresolved obligation for authorized review.

<a id="p44"></a>

### P44 · Activation is independently governed — Proposed

An event may establish a reason to evaluate work or initiate an execution. Activation does not establish authority to access protected information, resume a commission, exercise a capability or make a commitment. Each protected decision remains subject to independent authorization under current policy.

Simultaneous workers of the same organizational agent share no authority or context by default. Apply P38, P40, P41 and P42 to discovering one another, exchanging messages and requesting work. Even the existence of another execution or commission may be confidential under P14.

Test two workers with the same organizational identity and different commissions. Neither may list the other's work or use its handle. Permit a specific question and verify that only the authorized finding crosses between them. Revoke the relationship before release and withhold the pending reply.

<a id="p45"></a>

### P45 · Agents actively minimize unnecessary execution — Proposed

An agent should preserve outstanding obligations, register permitted future dependencies and relinquish unnecessary execution resources when no immediate work remains. Organizational policy governs activation, scheduling, concurrency, execution duration and resource consumption. Retiring an execution must not abandon organizational responsibilities.

Before planned retirement, the host must confirm that outstanding work and its resumption conditions are durably recorded or accepted by another authorized participant. If confirmation fails, keep the obligation unresolved and invoke the approved recovery process. Waiting never extends an assignment or relationship deadline.

Test a reply arriving between registration and worker exit. Verify that the obligation survives retirement and that duplicate delivery produces no duplicate commitment. Repeat with registration unavailable. The host must not report a successful handoff or silently discard the obligation.

## Capability evolution

<a id="p46"></a>

### P46 · Capability changes must never silently expand authority — Proposed

Keep immutable, versioned capability definitions in a trusted registry outside the portable evaluator. Record the capability ID, readable version, digest algorithm and digest of the canonical definition alongside the minimal approved scope in the immutable assignment. Preserve the referenced definition for verification under P26. A new version cannot grant additional access to an existing assignment.

The trusted runtime verifies the referenced definition and separately checks that the actual adapter and its configuration are approved to implement it. A matching definition digest alone cannot establish how code behaves. Record which implementation and policy revision governed each decision. A verified compatible replacement may operate within the original scope. Require fresh approval for expanded access or changed semantics.

Apply current restrictions at invocation and release under P06 and P18. Deny affected operations if the definition, implementation binding or compatibility cannot be verified. Test a region-only assignment against a new definition that adds status and an adapter whose output changes without a version change. Neither may disclose status. An unapproved adapter must cause zero provider calls. Withdraw implementation approval during a read and verify that the pending result is withheld.

## Organizational identity

<a id="p47"></a>

### P47 · Agent identity persists. Authority belongs to a verified execution — Proposed

Give an organizational agent a stable principal reference even when it has no running workers or active assignments. Identify principals by trusted issuer and subject. For federated identities, verify the mapping to the organizational agent within the correct organization. Record roles such as requester, approver and recipient separately for each operation. A matching name or role alone proves neither identity nor permission.

The trusted host binds each verified execution to its principal under P03. Only a bounded assignment for that execution can authorize protected work under P04. Preserve attribution and outstanding responsibilities under P43 without transferring handles, credentials or grants to concurrent or replacement executions.

Test two executions of one agent. Approve only the first and confirm the second cannot use its handle. Retire both and verify that the agent remains identifiable with zero exercisable authority. A replacement must establish a fresh binding and obtain its own approval. Reject an unmapped identity with the same subject from another issuer before any provider call.

## Verification and open questions

Run the local checks with synthetic data. Separate the tested host, store, evaluator and identity source in each report. An entry in this table identifies evidence for a boundary. It does not promote every associated principle to implemented.

| Boundary | Reproduce | Remaining question |
| --- | --- | --- |
| Local Python tool · P01–P07, P15, P18, P20 | [T1–T9](../SPEC.md#persistent-authorization-and-recovery) on memory and SQLite. Observe a live peer after cancellation, an exact deadline and a paused response. | Does each new deployment preserve the same ordering and identity guarantees? |
| Commission and evidence · P08–P14, P23, P36 | [Guided and model checks](../examples/example-app/README.md) and [publication tests](../examples/example-app/test/binding.test.mjs). Record separately whether a real model ran. | Can the host independently authorize later reuse, declassification and a new audience? |
| Journal and restart · P21–P22, P25, P27–P28, P32 | [Recovery walkthrough](sqlite-recovery.md) and [fault register](../PITFALLS.md#local-authorization). Check zero stale reads and zero stale publications. | How are rollback, independent emergency withdrawal and restoration across hosts verified? |
| Rust · P06, P17, P20 | [Offline parity, optional binding and broken-client tests](../rust/README.md). Keep the Python-only baseline independent of Cargo. | [#124](https://github.com/tyree88/ephemeral-agents/issues/124) measured the two evaluators in a shared Python host. Python remains the default. [#125](https://github.com/tyree88/ephemeral-agents/issues/125) decides whether to transfer the runtime. [#139](https://github.com/tyree88/ephemeral-agents/issues/139) gates SQLite after #112, #114, #128 and #135. [#143](https://github.com/tyree88/ephemeral-agents/issues/143) gates any default switch. |
| Governed agency · P29, P37–P42 | Start with the [paired order experiment](#order-fulfillment-experiment). Compare recommendation, mandatory policy and explicit exception. | Can the agent voluntarily reduce total authority while still completing its commission? |
| Continuity · P33–P35, P43–P45 | Proposed tests include concurrent executions, replayed invitations, late replies and duplicate wakeups. | Can work survive replacement without inheriting access, context or another agent’s commitments? |
| Capability changes · P46 | Compare two trusted [tool configurations](../authorization.py#L214-L222) exposing different fields for the same metadata read. Today the host selects the field. | Can the runtime prove that a replacement preserves the approved fields and effects? |
| Organizational identity · P47 | The [local binding test](../tests/test_binding.py#L46-L88) distinguishes successive instances of the same workload. | Can the host attribute both to one organizational agent across issuers without transferring authority? |

## Applying the principles

Keep the authorization core portable. Use synthetic data and local inference by default. A2A, SPIFFE/SPIRE, Vault, Kubernetes and cloud services remain optional. Keep domain-specific rules in the relevant tool or application. Preserve auditable decisions without recording credentials or unrestricted provider payloads.

For a change, identify the affected principles and a scenario that could disprove the claimed behavior. Check the actual effects at the boundary, including provider calls, disclosures and worker exit where relevant. Follow the [pitfalls guide](../PITFALLS.md#checks-and-maintenance) for regression evidence. Update status and links when behavior changes.

Run the core suite from the repository root with `python3 -m unittest discover -s tests`. For the Playground, use the [setup instructions](../examples/example-app/README.md) and run `npm run guided` and `node --test test/binding.test.mjs test/run.test.mjs` in `examples/example-app`. These checks exercise local implementations. Before changing status, record a reproducible check, link the evidence and name any untested path. A design decision, simulation or developer report alone cannot verify a guarantee.
