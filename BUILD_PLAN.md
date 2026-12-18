# Ephemeral Agents · Implementation plan

**First release:** an existing agent can lose access to one assignment while its session, other assignments and independently approved peers continue working.

[Product requirements](PRD.md) · [Architecture](ARD.md) · [Issue-ready spec](SPEC.md) · [Acceptance tests](SPEC.md#testing-decisions)

## Delivery order

1. **First change.** A1, P1 and A2–A6. Demonstrate one authorized read and one denied target with provider call counts. Use fixture identities only. This is a development slice, not a security demonstration.
2. **Local release.** A7–A12 and P2–P3. Exercise the protected tool directly using independently authenticated clients. Require T1–T9 before marking the release complete. P4 governs public distribution.
3. **Portability.** R1–R2. Reuse the suite with another identity source and launcher. Report only environments exercised.
4. **Optional SPIFFE/SPIRE.** S1–S8 exercise workload identity on a single trusted host.
5. **PostgreSQL integration.** PG1–PG9 connect an isolated local agent to the protected tool. SPIRE remains optional.
6. **Optional examples.** B covers local commissioning with an optional A2A adapter, C covers a draft-based token exchange and G covers GKE. Pick each independently. No example gates the local release.
7. **[Persistent authorization and recovery](#pa--persistent-authorization-and-recovery).** Compare memory and SQLite under the Python host. Keep memory as the default.
8. **[Rust transfer](#rust--transfer-the-trusted-authorization-runtime).** M1–M4 test the decision core in the Python host. M5–M7 move authority and enforcement to Rust. M8–M10 migrate clients, prove compatibility and switch the default.

## Task map

Use the [parent issue](https://github.com/tyree88/ephemeral-agents/issues/1) for live status. Close an issue only after the pass condition is observed. Attach the command, revision and redacted result to the change review. If a dependency changes, rerun its affected scenarios. Keep provider credentials out of the worker. See the architecture document for trust and timing assumptions.

### A · Prove the permission boundary locally

| Issue | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [#2](https://github.com/tyree88/ephemeral-agents/issues/2) | A1 | — | Define an offline scenario with an owner, two workers, a clock and an observable provider. | The scenario starts without an agent framework, network account or live model. |
| [#3](https://github.com/tyree88/ephemeral-agents/issues/3) | A2 | A1 | Give the synthetic provider alpha and beta metadata and a private sentinel field. | Provider fixtures can return either bucket. The tool must enforce scope. |
| [#4](https://github.com/tyree88/ephemeral-agents/issues/4) | A3 | A2 | Define a bounded request with worker, action, canonical resource, recipient, duration and request key. | Reject wildcards, unknown fields, unsupported operations and invalid durations. |
| [#5](https://github.com/tyree88/ephemeral-agents/issues/5) | A4 | A3 | Verify the approving owner and allowed assignment scope. | Reject unauthorized approvals and mismatched owner scope. T1. |
| [#6](https://github.com/tyree88/ephemeral-agents/issues/6) | A5 | A4 | Issue a handle per assignment with owner-scoped idempotency and a server deadline. | Duplicate approval returns the same assignment. Changed inputs conflict. T1. |
| [#7](https://github.com/tyree88/ephemeral-agents/issues/7) | A6 | A5 | Expose one protected metadata operation with validated target and filtered result. | T2. The approved read adds one provider call. Denials add zero. |
| [#8](https://github.com/tyree88/ephemeral-agents/issues/8) | A7 | A6 | Serialize authorized closure and live checks. Enforce expiry, terminal state and outage behavior. | T5–T6. No stale approval after recovery or restart. |
| [#9](https://github.com/tyree88/ephemeral-agents/issues/9) | A8 | A7 | Emit redacted structured decision events. | One trace reconstructs caller, task, agent, action, resource, result and reason. A sentinel token never appears. |
| [#10](https://github.com/tyree88/ephemeral-agents/issues/10) | A9 | A8 | Replace fixture identities in acceptance tests with two local processes bound to separate trusted channels. | T3. Reject missing identity, invented IDs and a copied handle. |
| [#11](https://github.com/tyree88/ephemeral-agents/issues/11) | A10 | A9 | Cancel one assignment while both clients and their original sessions remain live. | T4. Preserve both a peer on the same resource and another assignment for the same agent. |
| [#12](https://github.com/tyree88/ephemeral-agents/issues/12) | A11 | A10 | Recheck assignment and recipient before releasing a result. Correlate decision and provider evidence. | T7–T8. Suppress late and unauthorized results. Verify redaction. |
| [#13](https://github.com/tyree88/ephemeral-agents/issues/13) | A12 | A11 | Compare live decisions to a test-only snapshot with identical inputs and timing. | T9. Only the stale read changes from allowed to denied. |

**Checkpoint A.** Require T1–T9 to pass at the protected tool. Keep the snapshot comparator out of deployable code.

### P · Make the project reproducible for a public reader

| Issue | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [#14](https://github.com/tyree88/ephemeral-agents/issues/14) | P1 | A1 | Add ignore rules and synthetic sample configuration before the first implementation commit. | Local keys, tokens, cloud state, private traces and kubeconfigs are excluded. Scan staged files and history before publication. |
| [#15](https://github.com/tyree88/ephemeral-agents/issues/15) | P2 | A12, P1 | Document the offline command and run it in credential-free CI. | T1–T9 pass from a clean checkout without provider SDKs or a container engine. |
| [#16](https://github.com/tyree88/ephemeral-agents/issues/16) | P3 | P2 | Document the architecture, trust boundaries, threat model and a redacted trace in the README. | A reader can identify the standing privilege, what expires, who enforces resource scope and which tests ran live. |
| [#17](https://github.com/tyree88/ephemeral-agents/issues/17) | P4 | P3 | Review licensing, third-party assets, history and cloud instructions. | No private interview notes, employer details, real inventory or secrets. Publish only after explicit approval. |

### R · Prove portability

| Issue | ID | Depends | Change | Pass condition |
|---|---|---|---|
| [#18](https://github.com/tyree88/ephemeral-agents/issues/18) | R1 | P2 | Package the same behavioral tests for any launcher and identity verifier. | Run locally without cloud, container or provider SDK dependencies. Change the approval with inventory fixed and verify a different fresh assignment. |
| [#19](https://github.com/tyree88/ephemeral-agents/issues/19) | R2 | R1 | Select a second runtime with independent worker proof. A container runtime or G5 can supply this target. | Run the same suite and fixture on both. Compare decisions, caller binding and provider call counts with no platform branches in policy. Publish coverage only for targets tested. |

### S · Optional SPIFFE/SPIRE identity

[Run the lab](lab/README.md) · [Milestone](https://github.com/tyree88/ephemeral-agents/milestone/1)

| Issue | ID | Depends | Change |
|---|---|---|---|
| [#45](https://github.com/tyree88/ephemeral-agents/issues/45) | S1 | R2 | Centralize host binding and cleanup |
| [#46](https://github.com/tyree88/ephemeral-agents/issues/46) | S2 | S1 | Separate execution binding from workload identity |
| [#47](https://github.com/tyree88/ephemeral-agents/issues/47) | S3 | S2 | Boot and tear down a disposable SPIRE lab |
| [#48](https://github.com/tyree88/ephemeral-agents/issues/48) | S4 | S3 | Verify tool and worker X.509-SVIDs |
| [#49](https://github.com/tyree88/ephemeral-agents/issues/49) | S5 | S4 | Use authenticated channels at the protected tool |
| [#50](https://github.com/tyree88/ephemeral-agents/issues/50) | S6 | S5 | Replay shared cases against SPIRE |
| [#51](https://github.com/tyree88/ephemeral-agents/issues/51) | S7 | S6 | Verify renewal, cancellation and replacement |
| [#52](https://github.com/tyree88/ephemeral-agents/issues/52) | S8 | S7 | Record evidence, pitfalls and the architecture diagram |

### PG · Integrate a real agent with PostgreSQL

[Quickstart and evidence](examples/postgres/README.md) · [PR #63](https://github.com/tyree88/ephemeral-agents/pull/63)

| Issue | ID | Depends | Change |
| --- | --- | --- | --- |
| [#54](https://github.com/tyree88/ephemeral-agents/issues/54) | PG1 | — | Start and tear down isolated PostgreSQL |
| [#55](https://github.com/tyree88/ephemeral-agents/issues/55) | PG2 | PG1 | Read one region through the restricted view |
| [#56](https://github.com/tyree88/ephemeral-agents/issues/56) | PG3 | PG2 | Separate worker and database access |
| [#57](https://github.com/tyree88/ephemeral-agents/issues/57) | PG4 | PG3 | Verify enforcement with direct calls |
| [#58](https://github.com/tyree88/ephemeral-agents/issues/58) | PG5 | PG4 | Run model-selected tool calls |
| [#59](https://github.com/tyree88/ephemeral-agents/issues/59) | PG6 | PG5 | Demonstrate operator approval and cancellation |
| [#60](https://github.com/tyree88/ephemeral-agents/issues/60) | PG7 | PG6 | Verify a changed row after revocation |
| [#61](https://github.com/tyree88/ephemeral-agents/issues/61) | PG8 | PG4 | Run deterministic CI without inference |
| [#62](https://github.com/tyree88/ephemeral-agents/issues/62) | PG9 | PG7, PG8 | Reproduce the developer quickstart |

### B · Dynamic specialist delegation

[Milestone 3](https://github.com/tyree88/ephemeral-agents/milestone/3) runs without A2A. Keep owner approval separate from discovery.

| Issue | ID | Depends | Change and pass condition |
|---|---|---|---|
| [#21](https://github.com/tyree88/ephemeral-agents/issues/21) | B2 | A5 | Turn inventory into proposals only. Reject instructions and extra fields. |
| [#64](https://github.com/tyree88/ephemeral-agents/issues/64) | B2a | B2, A4 | Require an independent owner decision. Retries preserve scope and deadline. |
| [#22](https://github.com/tyree88/ephemeral-agents/issues/22) | B3 | B2a, A8 | Reserve one launch per approval and clean up partial starts. |
| [#23](https://github.com/tyree88/ephemeral-agents/issues/23) | B3a | B3, S1 | Bind the private channel to one execution. Swapped handles cause zero calls. |
| [#24](https://github.com/tyree88/ephemeral-agents/issues/24) | B4 | B3a | Release only a typed finding to the approved recipient. Close and retire. |
| [#25](https://github.com/tyree88/ephemeral-agents/issues/25) | B5 | B4 | Commit cancellation before shutdown. Block late findings. |
| [#26](https://github.com/tyree88/ephemeral-agents/issues/26) | B6 | B5 | Cancel A while B succeeds. Test outages and replay offline. |
| [#65](https://github.com/tyree88/ephemeral-agents/issues/65) | B7 | B6, PG9 | Count PostgreSQL lookups separately from deliveries in CI. |
| [#66](https://github.com/tyree88/ephemeral-agents/issues/66) | B8 | B7 | Reproduce from a clean checkout and record negative controls. |
| [#20](https://github.com/tyree88/ephemeral-agents/issues/20) | B1 | P2, B6 | Optional A2A adapter outside the milestone. Discover and submit through a real authenticated client. Preserve independent approval, cancellation and recipient checks. |

**Checkpoint B.** Trace two independent reviews through retirement. Label deterministic replays separately from live inference. Record a real protocol exchange only when running B1.

### M · Model-driven discovery and specialist delegation

[Milestone 4](https://github.com/tyree88/ephemeral-agents/milestone/4) uses local Qwen with synthetic inventory. Keep inference opt-in and preserve the deterministic comparison. Each row follows the previous one. M1 follows PG7 and B8.

| Issue | ID | Phase | Outcome |
|---|---|---|---|
| [#68](https://github.com/tyree88/ephemeral-agents/issues/68) | M1 | 1 | Connect one approved specialist to local Qwen |
| [#69](https://github.com/tyree88/ephemeral-agents/issues/69) | M2 | 1 | Verify each model finding against the admitted lookup |
| [#70](https://github.com/tyree88/ephemeral-agents/issues/70) | M3 | 1 | Exercise revocation and scope during model inference |
| [#71](https://github.com/tyree88/ephemeral-agents/issues/71) | M4 | 1 | Establish a repeatable specialist evaluation baseline |
| [#72](https://github.com/tyree88/ephemeral-agents/issues/72) | M5 | 2 | Let Qwen propose reviews from a list-only inventory |
| [#73](https://github.com/tyree88/ephemeral-agents/issues/73) | M6 | 2 | Route model proposals through independent owner decisions |
| [#74](https://github.com/tyree88/ephemeral-agents/issues/74) | M7 | 3 | Run live discovery and a live specialist in separate contexts |
| [#75](https://github.com/tyree88/ephemeral-agents/issues/75) | M8 | 3 | Bound model retries and test failures across role handoffs |
| [#76](https://github.com/tyree88/ephemeral-agents/issues/76) | M9 | 4 | Run two independently approved Qwen specialists concurrently |
| [#77](https://github.com/tyree88/ephemeral-agents/issues/77) | M10 | 4 | Challenge the evaluation with deliberate regressions |
| [#78](https://github.com/tyree88/ephemeral-agents/issues/78) | M11 | 4 | Publish the four-phase walkthrough and evidence |

### BYO · Bring Your Own Agent and the Playground

[Milestone 5](https://github.com/tyree88/ephemeral-agents/milestone/5) ships in [PR #95](https://github.com/tyree88/ephemeral-agents/pull/95) and keeps the SDK in [one example application](examples/example-app/README.md). After worker binding, the browser and database paths proceed independently until PLAY4. Keep A2A optional.

| ID | Issue | Outcome | Depends on |
| --- | --- | --- | --- |
| BYO1 | [#80](https://github.com/tyree88/ephemeral-agents/issues/80) | Public integration contract | Merged #79 |
| BYO2 | [#81](https://github.com/tyree88/ephemeral-agents/issues/81) | Standalone SDK application and deterministic tool turn | #80 |
| BYO3 | [#82](https://github.com/tyree88/ephemeral-agents/issues/82) | Verified execution binding | #81 |
| PLAY1 | [#90](https://github.com/tyree88/ephemeral-agents/issues/90) | Redacted stream and replay | #82 |
| PLAY2 | [#91](https://github.com/tyree88/ephemeral-agents/issues/91) | Accessible map and event history | #90 |
| PLAY3 | [#92](https://github.com/tyree88/ephemeral-agents/issues/92) | Owner decisions, reapproval and retirement | #91 |
| BYO4 | [#83](https://github.com/tyree88/ephemeral-agents/issues/83) | Per-request attribution on shared PostgreSQL | #82 |
| BYO5 | [#84](https://github.com/tyree88/ephemeral-agents/issues/84) | Revoke A while B continues | #83 |
| BYO6 | [#85](https://github.com/tyree88/ephemeral-agents/issues/85) | Expiry, outages, replay and recovery | #83 |
| BYO7 | [#86](https://github.com/tyree88/ephemeral-agents/issues/86) | Cancel between lookup, release and publication | #84 |
| PLAY4 | [#93](https://github.com/tyree88/ephemeral-agents/issues/93) | Guided browser comparison against measured SQL | #85, #86, #92 |
| BYO8 | [#87](https://github.com/tyree88/ephemeral-agents/issues/87) | Local Qwen discovery, selection and assessment | #85, #86, #93 |
| PLAY5 | [#94](https://github.com/tyree88/ephemeral-agents/issues/94) | Live browser comparison and model errors | #87 |
| BYO9 | [#88](https://github.com/tyree88/ephemeral-agents/issues/88) | Clean reproduction, review and documentation | #87, #94 |

### LVR · Live Agent Reasoning & Verified Decisions

| ID | Issue | Observable result | Depends |
| --- | --- | --- | --- |
| LVR1 | [#96](https://github.com/tyree88/ephemeral-agents/issues/96) | Measure release rule contradictions across wording variants | #94 |
| LVR2 | [#97](https://github.com/tyree88/ephemeral-agents/issues/97) | Verify one backup finding against released evidence | #96 |
| LVR3 | [#98](https://github.com/tyree88/ephemeral-agents/issues/98) | Let the independent peer finish after a model error | #97 |
| LVR4 | [#99](https://github.com/tyree88/ephemeral-agents/issues/99) | Distinguish a verified hold from an inconclusive review in the browser | #98 |
| LVR5 | [#100](https://github.com/tyree88/ephemeral-agents/issues/100) | Verify stock and pickup findings independently with local Qwen | #99 |
| LVR6 | [#101](https://github.com/tyree88/ephemeral-agents/issues/101) | Freeze test data per run across Guided and Live Qwen | #100 |
| LVR7 | [#102](https://github.com/tyree88/ephemeral-agents/issues/102) | Exercise revocation, retries, peer failures and shutdown in both reviews | #100 |
| LVR8 | [#103](https://github.com/tyree88/ephemeral-agents/issues/103) | Reproduce the walkthrough and report verified and inconclusive outcomes | #101, #102 |

### PA · Persistent authorization and recovery

[Project milestone 7](https://github.com/tyree88/ephemeral-agents/milestone/7) tracks the Python recovery experiment separately from Rust milestone M7.

| Steps | Verified boundary |
| --- | --- |
| PA1–PA2 · #106–107 | The Python host and evaluator run the [shared contract](SPEC.md#persistent-authorization-and-recovery) on memory. A retry receipt cannot reconstruct a live handle. |
| PA3–PA6 · #108–111 | The private SQLite store commits approval, retry mapping and journal together. Serialize terminal transitions with use and release. Fail closed on uncertain withdrawal. Verify replay and preserve disputes. |
| PA7 · [#112](https://github.com/tyree88/ephemeral-agents/issues/112) | Run T1–T9 separately on Python memory and SQLite, then exercise [process exits and contention](tests/test_sqlite_crash.py). A process exit does not simulate power loss. |
| PA8–PA9 · #113–114 | [Reproduce recovery](docs/sqlite-recovery.md) in the Playground. Show one initial read, zero on stale retry and conflict, and one on fresh approval. Only the final finding publishes. |

### RUST · Transfer the trusted authorization runtime

**Finish line.** A Python application and an independently running JavaScript worker can use the same Rust runtime. Rust owns the live authorization record, orders revocation against access, mediates provider calls and controls both result release and publication of findings. Removing the Python reference from the runtime path must leave these guarantees intact.

Keep the [decision library](rust/README.md) stateless. Put state and I/O in a separate trusted Rust host as the transfer progresses. Native adapters can launch workers, establish transport identity, execute provider calls and compute domain facts. Rust must bind that proof to the current worker, authorize the exact operation and enforce what crosses each boundary. Require a protected provider path inaccessible to the worker. A library loaded into a worker with independent provider credentials cannot enforce this design.

#### M1 · Match individual Python decisions

[GitHub milestone 8](https://github.com/tyree88/ephemeral-agents/milestone/8) tracks M1. RUST numbers identify tasks across the transfer. GitHub tracks the blockers for each task.

| ID | Issue | Observable result | Depends |
|---|---|---|---|
| RUST1 | [#116](https://github.com/tyree88/ephemeral-agents/issues/116) | Reproduce Python decisions and expiry transitions with synthetic inputs | A11 |
| RUST2 | [#117](https://github.com/tyree88/ephemeral-agents/issues/117) | Evaluate one metadata invocation or release in stateless Rust | #116 |
| RUST3 | [#118](https://github.com/tyree88/ephemeral-agents/issues/118) | Compare both implementations offline and catch an incorrect deadline check | #117 |

Run `cargo test --manifest-path rust/Cargo.toml --locked --offline` and `python3 -B -m unittest discover -s tests -v`. Require agreement on all 1,344 reference scenarios, including reasons and new expiry transitions. Check [1,128 distinct Rust inputs](rust/README.md#reproduce-from-the-repository-root) separately. The deliberate deadline error must fail. Verify the separate Rust job in a clean review build. M1 covers only `invoke` and `release` for `metadata.read`. Python still enforces live access.

#### M2 · Call Rust from the existing protected tool

[GitHub milestone 9](https://github.com/tyree88/ephemeral-agents/milestone/9) · [RUST4 · #119](https://github.com/tyree88/ephemeral-agents/issues/119) · [RUST5 · #120](https://github.com/tyree88/ephemeral-agents/issues/120)

**After M1.** Start with one opt-in native binding in [Authority.authorize](https://github.com/tyree88/ephemeral-agents/blob/580897427b910ac33ffe647afb93268afeb40f95/authorization.py#L111). Run [the paused read](https://github.com/tyree88/ephemeral-agents/blob/580897427b910ac33ffe647afb93268afeb40f95/tests/test_authorization.py#L238) through it first. Keep Python as the default during comparison. For a Rust-backed read, Python resolves identity and current state, evaluates under the authority lock, applies expiry and records the outcome. Release the lock for provider I/O and repeat with fresh facts before disclosure. Keep handles, credentials and provider data outside the binding.

**Pass when** the same [authorization suite](tests/test_authorization.py) runs against both engines with evidence that Rust executed twice for a successful read. Pause an admitted read, cancel and resume. Expect one provider call and zero deliveries. Exercise missing proof, invalid clock, exact deadline, unavailable binding and invalid return. Deny or refuse startup on failure. Never retry a failed Rust decision through Python. Keep specialist launch and binding explicitly on the reference path until covered. See PFL-008–013 and PFL-056.

#### M3 · Prove a broken SDK cannot release data

[GitHub milestone 10](https://github.com/tyree88/ephemeral-agents/milestone/10) · [RUST6 · #121](https://github.com/tyree88/ephemeral-agents/issues/121) · [RUST7 · #122](https://github.com/tyree88/ephemeral-agents/issues/122)

**After M2.** Put a synthetic provider behind the trusted host. Run a correct client and a separate process that retains stale approval, skips release checks, copies a peer handle, changes the target or retries during an outage. Observe provider calls, restricted audit events and actual client-visible bytes separately.

**Pass when** an isolated test-only control that trusts the stale client leaks a synthetic canary, while the protected path withholds it. A pre-call denial adds zero reads. Mid-read cancellation permits one read and zero releases. A peer still succeeds. Confirm the client lacks a direct route to the provider. Repeat after Rust takes over enforcement in M6. See PFL-002, PFL-011–013, PFL-022–023.

#### M4 · Decide whether to expand the transfer

Follow [ADR 0001](docs/adr/0001-trusted-runtime.md) and the [predeclared v1 comparison](docs/rust-m4-comparison.md). Security and portability lead the decision. The current comparison measures a Python host with two decision engines.

The [M4 results](docs/rust-m4-results.md) show matching observed behavior, ten performance passes and two inconclusive comparisons. The maintainer decision at #125 remains open.

[GitHub milestone 11](https://github.com/tyree88/ephemeral-agents/milestone/11) · [RUST8 · #123](https://github.com/tyree88/ephemeral-agents/issues/123) · [RUST9 · #124](https://github.com/tyree88/ephemeral-agents/issues/124) · [RUST10 · #125](https://github.com/tyree88/ephemeral-agents/issues/125)

**After M3.** Compare Python, native Rust and the Python-to-Rust call on identical allow, deny, expiry and mixed concurrent workloads. Separately time a complete protected read, including both checks. Record build profile, machine, sample counts, p50/p95/p99, throughput, memory, failures and clean-install cost. Measure cancellation under contention as well as successful calls.

**Pass when** there are zero unexplained security or behavioral differences and a repeatable comparison supports the next step. Set acceptable end-to-end overhead against the intended workload before measuring. If packaging or latency misses that budget, compare keeping the Python host with moving the entire protected call into Rust. Record the decision before M5. A faster isolated function alone cannot justify cutover.

#### M5 · Transfer assignment ownership and audit ordering

[GitHub milestone 12](https://github.com/tyree88/ephemeral-agents/milestone/12) · [RUST11 · #126](https://github.com/tyree88/ephemeral-agents/issues/126) · [RUST12 · #127](https://github.com/tyree88/ephemeral-agents/issues/127) · [RUST13 · #128](https://github.com/tyree88/ephemeral-agents/issues/128)

**After M4 approval to proceed.** Move approval validation, owner permissions, retry keys, secure handles, deadlines, terminal transitions and correlated redacted audit events into one in-memory Rust authority. Use one writer per assignment. Compare independent runs against Python rather than issuing two live approvals. Preserve the existing Python owner interface as an adapter.

**Pass when** [T1 and T4–T8](SPEC.md#testing-decisions) show concurrent identical retries issue one handle without extending its deadline, changed requests conflict, unauthorized closure fails, the first terminal transition wins, and old handles fail after restart. Exercise audit failure and unconfirmed revocation without reopening access. Confirm separate approved and requested resource aliases and no raw handles or payloads in the audit. See PFL-008–013.

#### M6 · Transfer worker binding and protected execution

Repeat the [M4 protected workload](docs/rust-m4-comparison.md) across the independent Rust process boundary, including transport, before claiming end-to-end improvement.

[GitHub milestone 13](https://github.com/tyree88/ephemeral-agents/milestone/13) · [RUST14 · #129](https://github.com/tyree88/ephemeral-agents/issues/129) · [RUST15 · #130](https://github.com/tyree88/ephemeral-agents/issues/130)

**After M5.** Move the enforcement sequence from [Host](workers.py#L79) and [MetadataTool](https://github.com/tyree88/ephemeral-agents/blob/580897427b910ac33ffe647afb93268afeb40f95/authorization.py#L132) to Rust. Bind authenticated channel evidence to one execution. Validate the actual request, mediate the provider, filter its result and recheck live proof, recipient and authority at release. Never hold an authority lock across provider I/O. Keep identity and provider integrations behind trusted adapters.

**Pass when** a Rust-hosted tool runs [T1–T9](SPEC.md#testing-decisions) with two real local clients and the M3 controls without Python making a decision. Test replacement, unbinding mid-read, disconnect, stale handle replay and independent peers. Confirm the live read deltas `1,0,1,1` against the frozen control `1,1,1,1`. Recheck revocation latency under load. See PFL-001–002, PFL-016–018 and PFL-022–023.

#### M7 · Transfer commissioning and final publication

[GitHub milestone 14](https://github.com/tyree88/ephemeral-agents/milestone/14) · [RUST16 · #131](https://github.com/tyree88/ephemeral-agents/issues/131) · [RUST17 · #132](https://github.com/tyree88/ephemeral-agents/issues/132)

**After M6.** Port the permission checks in [specialist commissioning](examples/delegation/review.py#L125) and [Playground publication](examples/example-app/runtime/host.py#L187). Distinguish permission to launch from proof of a bound worker. Preserve owner approval, one launch per approval, the original deadline, one-use evidence, intended recipient, claim verification and completion ordered against cancellation. Domain checks can stay in trusted adapters.

**Pass when** the four cases below reproduce under Rust, duplicate launch and publication retries fail, a cancelled peer leaves its sibling running, and a wrong worker, changed request ID or contradictory claim yields no finding. Run `python3 -B -m examples.delegation.demo` and the [delegation cases](tests/test_delegation.py) against both hosts. See PFL-024–029, PFL-031 and PFL-047.

| Cancellation committed | Provider reads | Releases to specialist | Findings delivered to reviewer |
|---|---:|---:|---:|
| Before invocation | 0 | 0 | 0 |
| During provider I/O, before release authorization | 1 | 0 | 0 |
| After release, before publication authorization | 1 | 1 | 0 |
| No cancellation | 1 | 1 | 1 |

Cancellation cannot recall an already authorized release. Use distinct observations for each column.

#### M8 · Keep clients independent of the runtime language

[GitHub milestone 15](https://github.com/tyree88/ephemeral-agents/milestone/15) · [RUST18 · #133](https://github.com/tyree88/ephemeral-agents/issues/133) · [RUST19 · #134](https://github.com/tyree88/ephemeral-agents/issues/134) · [RUST20 · #135](https://github.com/tyree88/ephemeral-agents/issues/135)

**After M7.** Provide a thin Python SDK and connect the existing [Playground bridge](examples/example-app/runtime/bridge.mjs) to the same Rust host. Keep the public worker surface limited to protected execution. A bound storage method delegates to `assignment.invoke()`. Keep owner commands on the private supervisor channel. Define compatible messages, limits, generic failures and behavior on version mismatch or host loss.

**Pass when** both clients produce the same observable outcomes on the M3 and M7 scenarios. Reusing a cancelled wrapper stays denied after fresh approval. Bypassing the wrapper cannot change authority. Reject oversized, ambiguous or duplicate fields, forged identity and unsupported versions before provider access. Demonstrate a non-Python client with no Python authorization service. See PFL-029 and PFL-032–034.

#### M9 · Prove parity across supported integrations

[GitHub milestone 16](https://github.com/tyree88/ephemeral-agents/milestone/16) · [RUST21 · #136](https://github.com/tyree88/ephemeral-agents/issues/136) · [RUST22 · #137](https://github.com/tyree88/ephemeral-agents/issues/137) · [RUST23 · #138](https://github.com/tyree88/ephemeral-agents/issues/138) · [RUST24 · #139](https://github.com/tyree88/ephemeral-agents/issues/139) (SQLite only) · [RUST25 · #140](https://github.com/tyree88/ephemeral-agents/issues/140)

**After M8.** Run each supported adapter against the Rust host. Start with local processes, then [Docker and SPIRE](PITFALLS.md#checks-and-maintenance), [PostgreSQL](examples/postgres/run.sh) and [Playground](examples/example-app/README.md) storage, release and order scenarios. Keep inference optional. Document the status of each adapter separately and retain a supported reference route for any unverified adapter until it migrates.

**Pass when** independent provider counters reconcile with requests, worker replacement requires new approval, dropped connections never erase reads and cleanup retires workers. Check 24 versus 25 hours, changed stock quantities and cancellation before publication. Run the relevant commands in [Checks and maintenance](PITFALLS.md#checks-and-maintenance), including browser reproduction. Report skips explicitly. A skipped path cannot be claimed as transferred. See PFL-014, PFL-018, PFL-035–038 and PFL-040–048.

**Conditional storage dependency.** [Persistent Authorization and Recovery](https://github.com/tyree88/ephemeral-agents/milestone/7) remains separate. Before enabling SQLite on a Rust host, [#139](https://github.com/tyree88/ephemeral-agents/issues/139) requires #112, #114, #128 and #135. Adapt the accepted contract after M5 and repeat the [shared read](https://github.com/tyree88/ephemeral-agents/issues/106), [crash and contention tests](https://github.com/tyree88/ephemeral-agents/issues/112) and [recovery walkthrough](https://github.com/tyree88/ephemeral-agents/issues/114) against Rust before switching that backend. Preserve verified history, reject every pre-restart handle and require fresh approval. Do not put persistence on the critical path for the in-memory host.

#### M10 · Switch the default and retire duplicate enforcement

[GitHub milestone 17](https://github.com/tyree88/ephemeral-agents/milestone/17) · [RUST26 · #141](https://github.com/tyree88/ephemeral-agents/issues/141) · [RUST27 · #142](https://github.com/tyree88/ephemeral-agents/issues/142) · [RUST28 · #143](https://github.com/tyree88/ephemeral-agents/issues/143)

**After M9 for each supported path.** Package the Rust runtime and thin clients. From a clean install, run the documented first read, cancellation, restart and reapproval. Compare with M4 on the same workload. Rehearse rollback to the previous compatible build using a controlled stop, invalidation of old handles and fresh approval. Never switch engines within a request or keep two live authorities.

**Pass when** clean builds, CI and a rollback rehearsal preserve the M3 and M7 outcomes, meet the agreed performance budget and leave no supported path silently relying on Python authorization. Keep Python as a test reference. Update installation steps, architecture diagrams, support matrix and pitfalls. Remove the old live implementation only after all supported consumers have moved and recovery is proven.

**Outside this transfer.** New discovery, information requests, evidence reuse and recomputation, extra providers, additional SDKs and distributed operation are separate product decisions. Preserve existing finding checks without adding these features to the migration.

### C · Optional WAG experiment

| Issue | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [#27](https://github.com/tyree88/ephemeral-agents/issues/27) | C1 | P2 | Bind each grant request to one verified worker and one active assignment. Use a local test identity provider first. | A worker cannot choose its own subject or claim another task. A second worker cannot claim the same slot. |
| [#28](https://github.com/tyree88/ephemeral-agents/issues/28) | C2 | C1 | Implement a lab issuer using a maintained JOSE library and generated local keys. Pin WAG draft 02. | The signed assertion uses oauth-wag+jwt, trusted issuer, unique subject, authorization-server audience, expiry, issued-at and unique grant ID. |
| [#29](https://github.com/tyree88/ephemeral-agents/issues/29) | C3 | C2 | Validate the JWT bearer grant with pinned issuer keys, algorithm, audience, lifetime and replay tracking. | Wrong issuer, type, audience, expiry and reused grant ID are rejected. Keys are never accepted from assertion-supplied URLs. |
| [#30](https://github.com/tyree88/ephemeral-agents/issues/30) | C4 | C3 | Issue an opaque access token bound to agent, assignment, tool API, allowed scope and deadline. | Scope expansion fails. Token expires by the earliest applicable deadline. No refresh token is issued. |
| [#31](https://github.com/tyree88/ephemeral-agents/issues/31) | C5 | C4, A7 | Validate token, worker proof and live assignment. Reject a valid unused assertion presented after cancellation. | A valid token reads only alpha. A grant assertion cannot be used as an API token. Cancellation blocks both a fresh grant and reuse of a live token. |
| [#32](https://github.com/tyree88/ephemeral-agents/issues/32) | C6 | C5, A10 | Run two specialists concurrently against separate authorized test tasks. | Each can only use its assigned resource. Cancelling one leaves the other working. |

**Checkpoint C.** This is a draft-based interoperability experiment with test workload proof. Do not label it a certified implementation. Keep test issuers out of deployed builds.

### G · Optional GKE deployment

| Issue | ID | Depends | Change | Pass condition |
|---|---|---|---|---|
| [#33](https://github.com/tyree88/ephemeral-agents/issues/33) | G0 | R1 | Write a deployment plan with project, region, estimated spend, time limit and explicit teardown inventory. | Review the plan before provisioning. Fixtures remain the default. |
| [#34](https://github.com/tyree88/ephemeral-agents/issues/34) | G1 | G0 | After cost approval, create a disposable GKE Autopilot environment and dedicated worker namespace. | Workload Identity Federation is enabled. No downloaded Google service-account keys exist. |
| [#35](https://github.com/tyree88/ephemeral-agents/issues/35) | G2 | G1 | Create the worker service account and restrict the launcher to approved Job shapes using RBAC plus admission policy. | A different service account, image, privileged pod or unapproved volume is rejected. Worker cannot create Jobs or read Secrets. |
| [#36](https://github.com/tyree88/ephemeral-agents/issues/36) | G3 | G2 | Launch a pinned worker image as a Job with a projected tool-audience token, bounded runtime, no automatic retry and cleanup TTL. | Observe the Job UID and pod UID. A timed-out Job is cleaned up. No default API token is mounted. |
| [#37](https://github.com/tyree88/ephemeral-agents/issues/37) | G4 | G3, A9 | Replace local proof with Kubernetes TokenReview and match the verified pod UID to its trusted Job owner UID and assignment. | Two pods sharing a service account get distinct subjects. A mismatched pod, wrong audience or deleted pod fails verification. |
| [#38](https://github.com/tyree88/ephemeral-agents/issues/38) | G5 | G4, R1 | Use pod proof plus the task handle over TLS. Repeat the R1 suite. | Verify the real pod on every call. Missing pod UID fails closed. No WAG dependency. |
| [#39](https://github.com/tyree88/ephemeral-agents/issues/39) | G6 | G5 | Bind only the tool API's Google principal to minimal metadata access on a disposable bucket. | The API reads approved metadata. The worker has no direct bucket access. Neither can read objects or write data. |
| [#40](https://github.com/tyree88/ephemeral-agents/issues/40) | G7 | G6 | Commit cancellation, retry with the worker alive, then terminate the Job. | The next API call fails before token expiry. Measure any in-flight work separately. Verify no replacement worker starts. |
| [#41](https://github.com/tyree88/ephemeral-agents/issues/41) | G8 | G7 | Tear down only resources created by this run. | Verify the cluster, bucket, temporary IAM bindings and any billable build artifacts are gone. Retain only redacted evidence. |

## References

- [A2A specification](https://a2a-protocol.org/latest/specification/) for task and artifact semantics.
- [WAG draft 02](https://datatracker.ietf.org/doc/html/draft-carleton-workload-authz-grant-02) for the self-acting workload grant.
- [GKE Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) for Google resource access.
- [Bound Kubernetes service-account tokens](https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/) for pod identity and TokenReview.
- [Kubernetes Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/) for execution, timeouts and cleanup.
