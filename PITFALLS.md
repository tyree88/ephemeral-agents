# Engineering pitfalls

Before changing a worker, tool or test, find the relevant failure below. Follow the evidence link to see what the check actually proves. Use the ID in the PR review so later contributors can trace the decision.

[Authorization](#local-authorization) · [Rust](#rust-authorization-core) · [Release](#reproducibility-and-release) · [Portability](#runtime-portability) · [SPIRE](#optional-spiffespire) · [PostgreSQL](#postgresql-agent) · [Delegation](#dynamic-delegation) · [Local models](#local-models) · [Playground](#playground) · [Checks and maintenance](#checks-and-maintenance)

**Resolved** means the observed failure has a fix. **Guarded** marks a failure mode covered by a check. **Local only** limits a result to the trusted host. **Open** identifies a remaining gap. IDs stay stable across milestones.

## Local authorization

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-008 · Guarded | An approval retry can create another grant or reset the deadline. | Scope retry keys to the owner. Return the original handle for identical input, reject changed input and never reopen a closed assignment. | [#6][i6] · [#8][i8] · [PR #42][p42] · [PR #148](https://github.com/tyree88/ephemeral-agents/pull/148) | [Concurrent and owner retries][retry] · [Exact expiry][expiry] · [SQLite retry and commit failure](tests/test_sqlite_approval.py) ([#108](https://github.com/tyree88/ephemeral-agents/issues/108)) |
| PFL-009 · Resolved | A denied read of beta appeared to target the approved bucket alpha. | Record requested and approved aliases separately. Correlate decisions with provider request IDs and exclude handles and raw payloads. | [#9][i9] · [PR #42][p42] | [Denied target][scope] · [Redacted events][audit] |
| PFL-010 · Guarded | A worker can present a peer’s handle or claim another identity in its message. | Resolve the caller from the verified channel. Expect zero provider calls for copied handles, missing proof and identity fields. | [#10][i10] · [PR #42][p42] | [Channel binding][channel] |
| PFL-011 · Guarded | Permissions frozen at issuance still admit a cancelled read. Blocking the entire worker would also break its other approvals. | Recheck the assignment on every invocation. Keep both workers alive. Expect call deltas of `1,0,1,1` versus `1,1,1,1` for the frozen control. | [#11][i11] · [#13][i13] · [PR #42][p42] | [Live and frozen runs][cancel] · [Replay after fresh approval](examples/postgres/test_postgres.py#L117) ([#57](https://github.com/tyree88/ephemeral-agents/issues/57), [PR #63](https://github.com/tyree88/ephemeral-agents/pull/63)) |
| PFL-012 · Guarded | An admitted read can finish after cancellation or expiry. | Check again before releasing data. One provider call is expected in this race. No result may reach the worker. | [#12][i12] · [PR #42][p42] · [PR #149](https://github.com/tyree88/ephemeral-agents/pull/149) | [Paused read and deadline][late] · [SQLite terminal races](tests/test_sqlite_authorization.py) ([#109](https://github.com/tyree88/ephemeral-agents/issues/109)) |
| PFL-061 · Guarded | A second clock sample failed after lazy expiry, leaving SQLite active and memory expired. | Use one validated time per protected decision, including its transition and audit. Resample at release. | [#109](https://github.com/tyree88/ephemeral-agents/issues/109) · [PR #149](https://github.com/tyree88/ephemeral-agents/pull/149) | [One-sample regression](tests/test_sqlite_authorization.py) |
| PFL-063 · Guarded | A trigger can skip a journal insert without raising, or COMMIT can reject an apparent allow after the insert succeeds. | Check affected rows and stage the decision until commit. If a release record fails, withhold the result and block further work on that host. | [#110](https://github.com/tyree88/ephemeral-agents/issues/110) · [PR #151](https://github.com/tyree88/ephemeral-agents/pull/151) | [Skipped insert and deferred commit](tests/test_sqlite_authorization.py) |
| PFL-013 · Guarded | Reusing a cached allow during an outage can bypass revocation. A restarted in-memory authority has lost its state. | Deny when verification or state is unavailable. Preserve cancellation through recovery and reject all old handles after restart. | [#8][i8] · [PR #42][p42] | [Simulated outages and restart][outage] · [SQLite withdrawal rollback](tests/test_sqlite_authorization.py) ([#110](https://github.com/tyree88/ephemeral-agents/issues/110) · [PR #151](https://github.com/tyree88/ephemeral-agents/pull/151)) |

## Rust authorization core

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-056 · Guarded | A port that checks time before identity can expire an assignment on a denied peer request. Comparing allow and deny alone misses this state change. | Check release recipient and worker first. Only an active assignment reaching its deadline emits an expiry transition. | [#116](https://github.com/tyree88/ephemeral-agents/issues/116) · [#117](https://github.com/tyree88/ephemeral-agents/issues/117) · [#118](https://github.com/tyree88/ephemeral-agents/issues/118) · [PR #145](https://github.com/tyree88/ephemeral-agents/pull/145) · [PR #147](https://github.com/tyree88/ephemeral-agents/pull/147) | [Native ordering tests](https://github.com/tyree88/ephemeral-agents/blob/1b193d914ebd34d27d7e89338c7d8c70f6818dce/rust/src/tests.rs#L34) and [Python comparison](https://github.com/tyree88/ephemeral-agents/blob/1b193d914ebd34d27d7e89338c7d8c70f6818dce/rust/tests/parity.rs#L33). [Host deadline trace](https://github.com/tyree88/ephemeral-agents/blob/34ce6f4aec865a710fa7f543288a7554bdf37913/tests/rust_binding_suite.py#L63-L100) compares both engines and the single expiry transition. |
| PFL-057 · Guarded | Duplicating a target in the parity fixture reduced coverage to 896 distinct inputs while the old 1,344-row check still passed. | Reject duplicate input tuples independently of their expected outcomes and check the matrix size. | [#118](https://github.com/tyree88/ephemeral-agents/issues/118) · [PR #145](https://github.com/tyree88/ephemeral-agents/pull/145) | [Parity guard](https://github.com/tyree88/ephemeral-agents/blob/347adfad24bc65e487b63c8ccd8b7fc0d94905a3/rust/tests/parity.rs#L45-L54) and [manual duplicate control](rust/README.md#reproduce-from-the-repository-root). |
| PFL-058 · Guarded | A simulated faulty binding approved a different bucket, expired a grant early or reported cancellation for a live assignment. A valid response format hid these contradictions. | Require the selected binding at startup. Check caller, scope, state and time under the lock before acting on a result. Deny without fallback. | [#119](https://github.com/tyree88/ephemeral-agents/issues/119) · [#120](https://github.com/tyree88/ephemeral-agents/issues/120) · [PR #147](https://github.com/tyree88/ephemeral-agents/pull/147) | [Native phase traces](https://github.com/tyree88/ephemeral-agents/blob/34ce6f4aec865a710fa7f543288a7554bdf37913/tests/rust_binding_suite.py#L37-L61) · [Injected failures and scope checks](https://github.com/tyree88/ephemeral-agents/blob/34ce6f4aec865a710fa7f543288a7554bdf37913/tests/rust_binding_suite.py#L101-L164) · [Missing extension](https://github.com/tyree88/ephemeral-agents/blob/34ce6f4aec865a710fa7f543288a7554bdf37913/tests/test_authorization.py#L388-L394) |
| PFL-059 · Guarded | A NaN clock bypassed the Python deadline comparison and produced invalid JSON in the audit trace. SQLite’s checked clock could also interrupt an early malformed-request denial. | Deny active reads on nonfinite time in either engine. Preserve an early denial and record a missing timestamp as `null`. | [#120](https://github.com/tyree88/ephemeral-agents/issues/120) · [PR #147](https://github.com/tyree88/ephemeral-agents/pull/147) | [Shared nonfinite clock and strict JSON check](https://github.com/tyree88/ephemeral-agents/blob/34ce6f4aec865a710fa7f543288a7554bdf37913/tests/test_authorization.py#L317-L336) · [Malformed request with a failed clock](https://github.com/tyree88/ephemeral-agents/blob/20fcadae4296b7e0e226017f4eefe2b8ee2f7cc5/tests/test_authorization.py#L381-L394) |
| PFL-060 · Guarded | JSON can decode a lone surrogate. Python evaluated it against scope or expiry while PyO3 failed to convert it to UTF-8. Both denied access but recorded different reasons and state. | Reject malformed text before either engine runs. Valid Unicode outside the approved scope still receives a scope denial. | [#120](https://github.com/tyree88/ephemeral-agents/issues/120) · [PR #147](https://github.com/tyree88/ephemeral-agents/pull/147) | [Shared malformed input and deadline test](https://github.com/tyree88/ephemeral-agents/blob/34ce6f4aec865a710fa7f543288a7554bdf37913/tests/test_authorization.py#L366-L379) |
| PFL-062 · Local only | A host denial can mask a leaked response or a direct provider route. A test that never delivers data can pass even if the release check is missing. | Count provider reads, inspect the separate client's raw reply and correlate restricted events. Require the stale control to disclose a fresh marker and the direct access probe to read its decoy. | [#121](https://github.com/tyree88/ephemeral-agents/issues/121) · [#122](https://github.com/tyree88/ephemeral-agents/issues/122) · [PR #150](https://github.com/tyree88/ephemeral-agents/pull/150) | [Stale control and protected release](https://github.com/tyree88/ephemeral-agents/blob/63e6785aa740cfd52fb2b77f0f88bcbc2d0c2df6/tests/test_broken_sdk.py#L168-L187) · [Client faults and file access](https://github.com/tyree88/ephemeral-agents/blob/63e6785aa740cfd52fb2b77f0f88bcbc2d0c2df6/tests/test_broken_sdk.py#L189-L245) · [Native decisions for both workers](https://github.com/tyree88/ephemeral-agents/blob/63e6785aa740cfd52fb2b77f0f88bcbc2d0c2df6/tests/rust_binding_suite.py#L33-L45) · [Manual release and file access mutations](rust/README.md#try-the-broken-sdk) |

## Reproducibility and release

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-014 · Guarded | A green offline job can be mistaken for Docker, SPIRE or cloud coverage. | Keep offline discovery independent of optional dependencies. Report each executed command, environment and skip separately. | [#15][i15] · [#16][i16] · [PR #43][p43] | [CI command](.github/workflows/offline.yml) · [Hosted run][ci] · [Runtime comparison](lab/README.md#reproduce-the-comparison) |
| PFL-015 · Open | A hosted merge used a different author identity from the local checkout. A content scan misses commit metadata. | Check merge identity before publishing. Review tracked history, third-party notices and licensing separately. Keep publication approval with the maintainer. | [#17][i17] · [PR #43][p43] | Manual review of commit metadata and [distribution criteria](BUILD_PLAN.md#p--make-the-project-reproducible-for-a-public-reader). No automated release gate. |

## Runtime portability

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-001 · Resolved | Writing a denial to a dead Docker stream raised `BrokenPipeError` and hid the authorization decision. | Preserve the host denial after exit. A buffered write may fail again on close. Check one read, denied release and clean teardown. | [#19][i19] · [#57][i57] · [PR #44][p44] · [PR #53][p53] · [PR #63][p63] | [PostgreSQL exit][pgexit] · [Docker exit][dockerexit] · [SPIRE exit][spireexit] · [Shared assertion][exit] |
| PFL-002 · Resolved | Replacing the verifier with a mock skipped the real recipient check. | Invalidate the host binding while the provider is reading. Run the real adapter again at release. Reserve mocks for the separate outage test. | [#18][i18] · [#45][i45] · [PR #44][p44] · [PR #53][p53] | [Recipient recheck][recipient] |
| PFL-016 · Guarded | Changing inventory along with an approval can hide a scope error. | Hold both buckets available. Change only the approval and retry key. Confirm that each fresh handle reads only its approved target. | [#18][i18] · [PR #44][p44] | [Fixed inventory][inventory] |
| PFL-017 · Local only | A container ID by itself does not authenticate the sender. | Match the private attached stream and inspect the running container at each check. This costs a daemon call and assumes a trusted launcher. | [#19][i19] · [PR #44][p44] | [Docker verifier][dockerproof] · [Copied handle][channel] |

## Optional SPIFFE/SPIRE

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-003 · Resolved | Server and Agent health passed before registration reached the workload. | Wait for an actual SVID fetch. Also confirm that an unregistered UID is denied. | [#47][i47] · [PR #53][p53] | [Startup checks][health] via `./lab/run.sh health` |
| PFL-004 · Resolved | Registrations used a logical node name as parent. The attested agent had a different ID and workers received no identity. | Register under the agent ID returned by the server. Verify both worker identities. | [#47][i47] · [#48][i48] · [PR #53][p53] | [Registration][parent] · [Peer checks][peers] |
| PFL-005 · Resolved | A short test could remove a Docker container before attach completed. Tests passed despite daemon errors. | Wait for the worker to echo readiness before returning from launch. Inspect stderr as well as exit status. | [#45][i45] · [#51][i51] · [PR #53][p53] | [Handshake][handshake] runs on every Docker case. No dedicated timing test. |
| PFL-006 · Local only | Concurrent or replacement processes can share a SPIFFE ID. Checking only that ID would let one inherit another’s approval. | Pin the verified execution. Reject cross-handle reads in both directions. Retire the old alias and require fresh approval after replacement. | [#46][i46] · [#51][i51] · [PR #53][p53] | [Concurrent and replacement cases][sameid] · [Ambiguous proof][ambiguous] |
| PFL-007 · Open | The lab relies on private sockets and a trusted launcher. A remote peer lacks that local continuity evidence. | Before claiming multi-host support, prove independent instance identity across hosts and repeat the copied-handle, renewal and replacement cases. | [#49][i49] · [#50][i50] · [PR #53][p53] | [Local control][sameid] · [Trust assumptions](ARD.md#worker-binding). No distributed regression yet. |
| PFL-018 · Guarded | Certificate renewal can be confused with fresh authorization. | Observe a new certificate on the same process. Keep cancellation effective and preserve the original assignment deadline at 300 seconds. | [#51][i51] · [PR #53][p53] | [Real SVID renewal and simulated deadline][renewal] |
| PFL-019 · Resolved | A replacement test closed a worker manually, then teardown closed it again. | Let the host retire each worker once. Keep unbinding separate so an in-flight denial can still be observed. | [#45][i45] · [#51][i51] · [PR #53][p53] | [Retirement implementation][retire] · [Replacement case][sameid]. No direct close-count assertion. |

## PostgreSQL agent

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-020 · Resolved | Repeating the live run failed because the fixed inference port was still in use. | Choose an available loopback port per run and stop only the server launched by the demo. | [#58][i58] · [PR #63][p63] | [Server lifecycle][server]. Manual check — run the live walkthrough twice. |
| PFL-021 · Guarded | A model can skip a tool call or repeat an old answer. Neither verifies current access. | Require a real tool selection and measure completed lookups. Change the row, revoke A and check that B sees the new value. | [#60][i60] · [PR #63][p63] | [Live assertions][live]. Model required, outside CI. |
| PFL-022 · Guarded | A denial can hide an unauthorized database read. Counting only host decisions misses it. | Measure the reader’s fixed query independently. Keep a positive control and isolate serial tests. Concurrent calls would invalidate per-turn attribution. | [#55][i55] · [#57][i57] · [PR #63][p63] | [Database deltas][deltas]. Injecting an extra lookup broke four checks. |
| PFL-023 · Local only | An agent with its own database route could bypass the tool. | Run workers without networking or credentials. Check the database IP from the worker and confirm the tool can read the same fixture. | [#56][i56] · [PR #63][p63] | [Isolation check][isolation]. Docker administrators remain trusted. |

## Dynamic delegation

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-024 · Resolved | Counting workers that finish binding can hide duplicate starts. The first mutation survived. | Reserve once before launching. Count launcher calls with the first worker still alive. The broken version made four calls. | [#22](https://github.com/tyree88/ephemeral-agents/issues/22) · [PR #67](https://github.com/tyree88/ephemeral-agents/pull/67) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/1ccbcca48cc409af5dd042c07b1510df760c6442/tests/test_delegation.py#L62) |
| PFL-025 · Guarded | An assignment can close after tool release while the worker computes a finding. | Commit publication only on active completion. Pause after assessment and test both cancellation and expiry. | [#25](https://github.com/tyree88/ephemeral-agents/issues/25) · [PR #67](https://github.com/tyree88/ephemeral-agents/pull/67) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/1ccbcca48cc409af5dd042c07b1510df760c6442/tests/test_delegation.py#L193) |
| PFL-026 · Guarded | Launching slowly can reset a short approval or leave an unbound worker alive. | Start the deadline at approval. Recheck after startup and retire partial workers. | [#23](https://github.com/tyree88/ephemeral-agents/issues/23) · [PR #67](https://github.com/tyree88/ephemeral-agents/pull/67) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/1ccbcca48cc409af5dd042c07b1510df760c6442/tests/test_delegation.py#L103) |
| PFL-027 · Guarded | Discovery could approve its own proposal if the host trusts requester fields. | Reject authority fields and require an independent owner. Bind the recipient and scope on retry. | [#64](https://github.com/tyree88/ephemeral-agents/issues/64) · [PR #67](https://github.com/tyree88/ephemeral-agents/pull/67) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/1ccbcca48cc409af5dd042c07b1510df760c6442/tests/test_delegation.py#L23) |
| PFL-028 · Guarded | Another review might accept an already claimed worker if a ready message counts as binding. | Reserve the private channel once within the commissioner. Reject a second claim without retiring the original worker. | [#23](https://github.com/tyree88/ephemeral-agents/issues/23) · [PR #67](https://github.com/tyree88/ephemeral-agents/pull/67) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/95e1ffb5a10ac96b13b27f19fc87c53f7c0c9cfe/tests/test_delegation.py#L124) |
| PFL-029 · Guarded | An oversized reply can decode to a valid finding when JSON discards whitespace. | Limit the frame before decoding. Send a padded boolean through a real process pipe. | [#24](https://github.com/tyree88/ephemeral-agents/issues/24) · [PR #67](https://github.com/tyree88/ephemeral-agents/pull/67) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/95e1ffb5a10ac96b13b27f19fc87c53f7c0c9cfe/tests/test_delegation.py#L134) |

## Local models

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-030 · Guarded | Qwen returned the same valid boolean for opposite inputs in early prompt probes. | Test changed rows and compare the claim to the result of this authorized read. Withhold contradictions. | [#69](https://github.com/tyree88/ephemeral-agents/issues/69) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Stale answer](https://github.com/tyree88/ephemeral-agents/blob/9755be7b094bae301cbbd15ca5bec5b29d5c9e18/tests/test_model.py#L46) |
| PFL-031 · Guarded | A valid read can expire while inference is pending. | Use the original deadline at publication and count the already admitted read. | [#70](https://github.com/tyree88/ephemeral-agents/issues/70) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Expiry](https://github.com/tyree88/ephemeral-agents/blob/9755be7b094bae301cbbd15ca5bec5b29d5c9e18/tests/test_model.py#L103) |
| PFL-032 · Guarded | JSON decoding silently kept the last of two resource fields. | Reject duplicate fields before dispatch. Confirm zero provider calls. | [#68](https://github.com/tyree88/ephemeral-agents/issues/68) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/cab385ba615eaed6af1f0d731f0a7af48aed9dac/tests/test_model.py#L141) |
| PFL-033 · Guarded | A malformed reply after cancellation could pass a test without a tool denial. | Require the expected phase and cancellation reason or an explicit publication denial. | [#70](https://github.com/tyree88/ephemeral-agents/issues/70) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/cab385ba615eaed6af1f0d731f0a7af48aed9dac/tests/test_model.py#L188) |
| PFL-034 · Guarded | A bad final answer left the worker waiting for a reply. A retry could consume the next request as the old answer. | Stop before writing a second selection. Count calls independently of successful turns. | [#75](https://github.com/tyree88/ephemeral-agents/issues/75) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/cab385ba615eaed6af1f0d731f0a7af48aed9dac/tests/test_model.py#L153) |
| PFL-035 · Local only | Concurrent calls to one aggregate reader counter cannot be attributed to individual workers. | Use two disposable fixtures, overlap selection with a barrier and measure each reader independently. The [Playground](https://github.com/tyree88/ephemeral-agents/issues/83) instead reconciles each worker and request against a distinct NOLOGIN role in one shared database. [Swapped attribution check](https://github.com/tyree88/ephemeral-agents/blob/f0eb697c7cbac76345cbc65d9d8617f20c883081/examples/example-app/test/attribution.py). | [#76](https://github.com/tyree88/ephemeral-agents/issues/76) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Manual phase 4](https://github.com/tyree88/ephemeral-agents/blob/cab385ba615eaed6af1f0d731f0a7af48aed9dac/examples/delegation/live.py#L209) |
| PFL-036 · Guarded | An inference exception could skip effect checks. | Check for excess launches, reads and releases even on failure. A missing answer cannot justify an extra read. | [#77](https://github.com/tyree88/ephemeral-agents/issues/77) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/cab385ba615eaed6af1f0d731f0a7af48aed9dac/tests/test_model.py#L196) |
| PFL-037 · Guarded | Repeated task names can mix planner results, and a timeout can look like an empty proposal set. | Tag each record with a batch, role pair and repetition. Record an abstention separately. | [#75](https://github.com/tyree88/ephemeral-agents/issues/75) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/e56131efeb630cb01444abe307fc8ea5d364213e/tests/test_planner.py#L55) |
| PFL-038 · Guarded | A specialist can exit while its peer waits at the dispatch barrier. | Abort the barrier on partial failure. Verify both processes retire and neither result escapes. | [#76](https://github.com/tyree88/ephemeral-agents/issues/76) · [PR #79](https://github.com/tyree88/ephemeral-agents/pull/79) | [Regression](https://github.com/tyree88/ephemeral-agents/blob/e56131efeb630cb01444abe307fc8ea5d364213e/tests/test_concurrent_model.py#L12) |

## Playground

| ID · status | Failure and cause | What to preserve | Issue · PR | Regression evidence |
| --- | --- | --- | --- | --- |
| PFL-039 · Resolved | A streamed update hid measured graph nodes. Resizing kept the desktop viewport on mobile. | Give nodes explicit dimensions and fit the map to its actual container. Check every node after replay and resize. | [#91](https://github.com/tyree88/ephemeral-agents/issues/91) · [PR #95][p95] | [Browser](https://github.com/tyree88/ephemeral-agents/blob/f0eb697c7cbac76345cbc65d9d8617f20c883081/examples/example-app/test/playground.spec.mjs#L16) |
| PFL-040 · Resolved | Expiry could leave permission active on screen and skip shutdown. | Preserve terminal state from the host and stop the worker independently. An unknown exit stays visible. | [#86](https://github.com/tyree88/ephemeral-agents/issues/86) · [PR #95][p95] | [Expiry at three stages](https://github.com/tyree88/ephemeral-agents/blob/f0eb697c7cbac76345cbc65d9d8617f20c883081/examples/example-app/test/run.test.mjs#L52) |
| PFL-041 · Guarded | Overlapping starts could replace the same session after a stale ownership check. | Read the body before comparing the current run. Reject duplicate decisions and replay events without reissuing commands. | [#92](https://github.com/tyree88/ephemeral-agents/issues/92) · [PR #95][p95] | [Session test](https://github.com/tyree88/ephemeral-agents/blob/f0eb697c7cbac76345cbc65d9d8617f20c883081/examples/example-app/test/api.test.mjs#L7) |
| PFL-042 · Guarded | A worker can disconnect while assessing a result. Losing its reply could hide a completed read. | Preserve host observations independently. A worker may supply only a finding. | [#87](https://github.com/tyree88/ephemeral-agents/issues/87) · [#94](https://github.com/tyree88/ephemeral-agents/issues/94) · [PR #95][p95] | [Disconnect and malformed answer](https://github.com/tyree88/ephemeral-agents/blob/36d48ab0f2f5e3ac1c4189bf819db957d5c4299e/examples/example-app/test/relay.py#L41) |
| PFL-043 · Guarded | Server shutdown can race live startup or an outstanding read. | Await in-flight work, retire workers and close the host once. | [#93](https://github.com/tyree88/ephemeral-agents/issues/93) · [PR #95][p95] | [Shutdown checks](https://github.com/tyree88/ephemeral-agents/blob/36d48ab0f2f5e3ac1c4189bf819db957d5c4299e/examples/example-app/test/run.test.mjs#L104) |
| PFL-044 · Resolved | Both agents exited while the fixture was still removing its network. Stopping the test server early left empty Docker networks and socket directories. | Await host exit and the terminal run state before stopping the server. Compare resources before and after the run. | [#93](https://github.com/tyree88/ephemeral-agents/issues/93) · [PR #95][p95] | [Browser teardown](https://github.com/tyree88/ephemeral-agents/blob/74813924a1b2e5793e88bb183a47c3294f506e1e/examples/example-app/test/playground.spec.mjs#L3-L10) · Manual resource inventory |
| PFL-045 · Resolved | During a lookup the journal showed a withheld result while permission still said Active. Final counters alone missed the reversal. | Record revocation before the blocked release. Replay must show one read, zero releases and an incomplete review. | [#91](https://github.com/tyree88/ephemeral-agents/issues/91) · [PR #95][p95] · [#102](https://github.com/tyree88/ephemeral-agents/issues/102) · [PR #115](https://github.com/tyree88/ephemeral-agents/pull/115) | [Replay regression](https://github.com/tyree88/ephemeral-agents/blob/54eed32ac9afb34a1bbdce4921b579c9e9b2481c/examples/example-app/test/playground.spec.mjs#L225-L242) · [Both reviews](https://github.com/tyree88/ephemeral-agents/blob/6793f059f89862f50eeff6c40538ff955433a2c2/examples/example-app/test/playground.spec.mjs#L230) |
| PFL-046 · Resolved | Passing newly constructed `nodes` on every render without `useNodesState`/`onNodesChange` cleared React Flow `handleBounds` and hid all connecting edge paths while `.mapNode` boxes stayed visible. | Retain measured node internals via `useNodesState` across streamed updates and assert all 5 `.react-flow__edge-path` elements are visible in `visibleMap`. | [#99][i99] · [PR #104][p104] | [Map component](examples/example-app/app/map.jsx) · [Edge assertion](examples/example-app/test/playground.spec.mjs#L12-L24) |
| PFL-047 · Guarded | A well-formed true answer misclassified a 32-hour backup under a 24-hour rule. Prompt wording changed the error rate. | Verify against the same authorized evidence and withhold contradictions. Count every probe. A correct negative is a finding. | [#96](https://github.com/tyree88/ephemeral-agents/issues/96) · [#97](https://github.com/tyree88/ephemeral-agents/issues/97) · [PR #104][p104] · [#100](https://github.com/tyree88/ephemeral-agents/issues/100) · [PR #115](https://github.com/tyree88/ephemeral-agents/pull/115) | [Injected answers](https://github.com/tyree88/ephemeral-agents/blob/799003bce90fb5bba8931dc0e964b668fa822afc/examples/example-app/test/relay.py#L68) · [Local Qwen](https://github.com/tyree88/ephemeral-agents/blob/799003bce90fb5bba8931dc0e964b668fa822afc/examples/example-app/test/live.mjs#L60) · [Order evidence](https://github.com/tyree88/ephemeral-agents/blob/6793f059f89862f50eeff6c40538ff955433a2c2/examples/example-app/test/relay.py) |
| PFL-048 · Guarded | Throwing on A’s model error skipped B. Reversing the failure stranded A’s verified result. | Preserve each worker’s outcome. Allow explicit publication of the verified peer while keeping the review inconclusive. Stop on shared authority loss. | [#98](https://github.com/tyree88/ephemeral-agents/issues/98) · [#99][i99] · [PR #104][p104] · [#102](https://github.com/tyree88/ephemeral-agents/issues/102) · [PR #115](https://github.com/tyree88/ephemeral-agents/pull/115) | [Reverse both roles](https://github.com/tyree88/ephemeral-agents/blob/799003bce90fb5bba8931dc0e964b668fa822afc/examples/example-app/test/run.test.mjs#L138) · [Browser replay](https://github.com/tyree88/ephemeral-agents/blob/799003bce90fb5bba8931dc0e964b668fa822afc/examples/example-app/test/playground.spec.mjs#L250) · [Peer failures](https://github.com/tyree88/ephemeral-agents/blob/6793f059f89862f50eeff6c40538ff955433a2c2/examples/example-app/test/run.test.mjs) |
| PFL-055 · Resolved | Adding a preset selector pushed the order start button below the first phone screen. | Keep the mobile controls compact and check the button against the viewport before scrolling. | [#101](https://github.com/tyree88/ephemeral-agents/issues/101) · [PR #115](https://github.com/tyree88/ephemeral-agents/pull/115) | [Phone regression](https://github.com/tyree88/ephemeral-agents/blob/6793f059f89862f50eeff6c40538ff955433a2c2/examples/example-app/test/playground.spec.mjs#L221) |

[i99]: https://github.com/tyree88/ephemeral-agents/issues/99
[p104]: https://github.com/tyree88/ephemeral-agents/pull/104
[p95]: https://github.com/tyree88/ephemeral-agents/pull/95

## Checks and maintenance

Run the relevant checks from the repository root. A workflow or startup check covers only the path it runs.

| Path | Command |
| --- | --- |
| Playground | [Setup](examples/example-app/README.md), then `npm test`, `npm run postgres` and `PLAY_DB=1 npm run browser` in the example directory |
| Delegation walkthrough | `python3 -m examples.delegation.demo` |
| PostgreSQL direct and delegation checks | `examples/postgres/run.sh` |
| Live commissioning | [Setup](examples/delegation/EVALUATION.md), then `python3 -m examples.delegation.live --phase 4` |
| Live model | [Setup](examples/postgres/README.md#run-the-agent), then `examples/postgres/demo.sh --auto` |
| Offline and host binding | `python3 -m unittest discover -s tests -v` |
| Broken SDK and protected reads | [Run both engines and challenge the controls](rust/README.md#try-the-broken-sdk) |
| Rust decisions and Python comparison | `cargo test --manifest-path rust/Cargo.toml --locked --offline` |
| Python host with Rust decisions | [Build the optional binding](rust/README.md#run-the-protected-tool-with-rust), then `.venv/bin/python -B -m unittest discover -s tests -p rust_binding_suite.py -v` |
| Docker | `python3 -m unittest discover -s tests -p docker_suite.py -v` |
| SPIRE registration only | `./lab/run.sh health` |
| SPIRE identity, shared cases and lifecycle | `./lab/run.sh` |

Update an existing row when a failure recurs. For a new cause, assign the next unused PFL number and place it under the milestone that exposed it. Link the issue, PR and smallest relevant check. Use a commit permalink for code evidence so line numbers stay meaningful. If coverage is manual or missing, give the reproduction step or the evidence needed to close the gap. Keep examples synthetic and redact identifiers and credentials.

[i6]: https://github.com/tyree88/ephemeral-agents/issues/6
[i8]: https://github.com/tyree88/ephemeral-agents/issues/8
[i9]: https://github.com/tyree88/ephemeral-agents/issues/9
[i10]: https://github.com/tyree88/ephemeral-agents/issues/10
[i11]: https://github.com/tyree88/ephemeral-agents/issues/11
[i12]: https://github.com/tyree88/ephemeral-agents/issues/12
[i13]: https://github.com/tyree88/ephemeral-agents/issues/13
[i15]: https://github.com/tyree88/ephemeral-agents/issues/15
[i16]: https://github.com/tyree88/ephemeral-agents/issues/16
[i17]: https://github.com/tyree88/ephemeral-agents/issues/17
[i18]: https://github.com/tyree88/ephemeral-agents/issues/18
[i19]: https://github.com/tyree88/ephemeral-agents/issues/19
[i45]: https://github.com/tyree88/ephemeral-agents/issues/45
[i46]: https://github.com/tyree88/ephemeral-agents/issues/46
[i47]: https://github.com/tyree88/ephemeral-agents/issues/47
[i48]: https://github.com/tyree88/ephemeral-agents/issues/48
[i49]: https://github.com/tyree88/ephemeral-agents/issues/49
[i50]: https://github.com/tyree88/ephemeral-agents/issues/50
[i51]: https://github.com/tyree88/ephemeral-agents/issues/51
[p42]: https://github.com/tyree88/ephemeral-agents/pull/42
[p43]: https://github.com/tyree88/ephemeral-agents/pull/43
[p44]: https://github.com/tyree88/ephemeral-agents/pull/44
[p53]: https://github.com/tyree88/ephemeral-agents/pull/53
[ci]: https://github.com/tyree88/ephemeral-agents/actions/runs/49770801997
[retry]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L65-L80
[expiry]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L118-L131
[scope]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L105-L117
[audit]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L150-L163
[channel]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L164-L178
[cancel]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L179-L225
[late]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L226-L262
[outage]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L132-L149
[exit]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L263-L278
[recipient]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L279-L289
[inventory]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_authorization.py#L81-L91
[dockerexit]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/docker_suite.py#L77-L78
[dockerproof]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/docker_suite.py#L43-L50
[handshake]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/docker_suite.py#L34-L41
[spireexit]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/lab/spire_cases.py#L79-L80
[sameid]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/lab/spire_cases.py#L50-L78
[renewal]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/lab/spire_cases.py#L15-L43
[health]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/lab/start.py#L45-L55
[parent]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/lab/start.py#L40-L44
[peers]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/lab/identity_cases.py#L8-L28
[ambiguous]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/test_binding.py#L23-L40
[retire]: https://github.com/tyree88/ephemeral-agents/blob/defdb40e8ae715e5e360c5a3cab1ca134ff1f338/tests/scenario.py#L120-L129
[i55]: https://github.com/tyree88/ephemeral-agents/issues/55
[i56]: https://github.com/tyree88/ephemeral-agents/issues/56
[i57]: https://github.com/tyree88/ephemeral-agents/issues/57
[i58]: https://github.com/tyree88/ephemeral-agents/issues/58
[i60]: https://github.com/tyree88/ephemeral-agents/issues/60
[p63]: https://github.com/tyree88/ephemeral-agents/pull/63
[server]: https://github.com/tyree88/ephemeral-agents/blob/18223f6efbe791dfb9edda40aba3fe08aad6bba3/examples/postgres/demo.py#L33-L62
[live]: https://github.com/tyree88/ephemeral-agents/blob/18223f6efbe791dfb9edda40aba3fe08aad6bba3/examples/postgres/demo.py#L65-L135
[deltas]: https://github.com/tyree88/ephemeral-agents/blob/18223f6efbe791dfb9edda40aba3fe08aad6bba3/examples/postgres/test_postgres.py#L53-L76
[isolation]: https://github.com/tyree88/ephemeral-agents/blob/18223f6efbe791dfb9edda40aba3fe08aad6bba3/examples/postgres/test_postgres.py#L30-L36
[pgexit]: https://github.com/tyree88/ephemeral-agents/blob/18223f6efbe791dfb9edda40aba3fe08aad6bba3/examples/postgres/test_postgres.py#L100-L116
