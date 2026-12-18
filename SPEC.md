# Enforce revocable task access for existing agents

Status: ready-for-agent

## Problem Statement

I operate agents that outlive individual tasks. When I cancel a review, the agent may still have a valid session and its original credential. I need the tool to stop further access for that assignment without disrupting another reviewer of the same resource. I also need evidence that a denied request never reached storage.

## Solution

Bind an independently authenticated worker to an approved operation, resource, recipient and deadline. Have the protected tool check the current assignment before each call and before releasing results. Demonstrate the behavior offline with two agents, two synthetic buckets and one instrumented provider. Existing agents keep their own runtime and communication protocol.

## User Stories

1. As an integrator, I want to protect an existing tool, so that I can keep my agent framework.
2. As an owner, I want to approve a named worker, so that other workers cannot inherit its assignment.
3. As an owner, I want to specify one operation and resource, so that approval for metadata cannot authorize content reads or writes.
4. As an owner, I want to select the recipient, so that findings reach only the approved party.
5. As an owner, I want a server-enforced deadline, so that a worker cannot extend its own access.
6. As an operator, I want safe retries of approval requests, so that delivery retries cannot create extra authority.
7. As an integrator, I want changed requests under a reused key rejected, so that approval cannot silently change.
8. As a worker, I want to reference my assignment without receiving storage credentials, so that provider secrets stay outside my context.
9. As a tool developer, I want to verify the caller separately from the handle, so that copying a handle confers no access.
10. As a tool developer, I want to authorize the actual resource arguments, so that a different target cannot be substituted.
11. As an owner, I want to cancel one active assignment, so that an authenticated worker loses access before its session expires.
12. As a second reviewer, I want my independent assignment to continue, so that another worker's cancellation cannot disrupt my review.
13. As an operator, I want completion to close access, so that jobs cannot continue using a finished assignment.
14. As an owner, I want repeated cancellation to be safe, so that retries cannot reopen access.
15. As an operator, I want closure requests authenticated, so that unrelated users cannot interrupt work.
16. As a recipient, I want a filtered finding, so that I receive only authorized fields.
17. As an owner, I want release checked after a slow read, so that a cancelled assignment cannot release a newly evaluated result.
18. As an operator, I want unavailable state to deny access, so that stale permissions never substitute for a decision.
19. As an auditor, I want correlated decision and provider records, so that I can distinguish a blocked read from a failed provider call.
20. As an operator, I want sensitive data excluded from traces, so that debugging does not disclose credentials or payloads.
21. As a contributor, I want an offline comparison against permissions frozen at issuance, so that I can see what live checks change.
22. As a maintainer, I want the same behavioral suite across runtimes, so that compatibility claims have reproducible evidence.

## Implementation Decisions

- Start with a portable authorization service and a protected metadata tool in one trusted local process. Use two independently authenticated clients. Separate identity verification, assignment lifecycle, enforcement and provider access by responsibility.
- Create an owner-scoped idempotent assignment with an opaque handle. Bind the worker, approved metadata action, canonical bucket, recipient and deadline. The tool obtains identity from the trusted channel. Treat claims supplied by the model as untrusted.
- Only the owner may approve or end an assignment in this slice. Active assignments can end by cancellation, completion or expiry. No terminal state can transition back to active.
- Commit cancellation before acknowledging it. Check live state for each invocation. An admitted operation can finish, but release requires a new decision. Deny on unavailable evidence.
- Restrict provider access to the tool. Record structured decisions and non-secret correlations. Use a synthetic provider and deterministic time for reproducibility.

## Testing Decisions

**Primary acceptance boundary:** exercise the public protected-tool interface directly with two authenticated clients. Use owner operations for setup and cancellation. Observe returned decisions, released fields, redacted audit events and provider call deltas. Avoid testing private methods, internal storage layout or model compliance. The design's three-read example and the reviewed projects' worker binding and revocation examples supply prior art.

| ID | Exercise | Required observation |
|---|---|---|
| T1 | Approve alpha twice. Change the target under the same key. Try an unauthorized owner and invalid duration. | One assignment. Conflict on changed input. Unauthorized and malformed requests create no authority. A separate authorized approval for beta succeeds. |
| T2 | Read approved alpha, then beta with the same handle. Try an unsupported action and ambiguous target. | Only the first reaches storage. Return only approved fields. Each denial adds zero calls. |
| T3 | Have B present A's handle using B's channel. Supply a claimed A identity. Repeat with missing proof. | All fail before storage. Each worker's own valid request succeeds. |
| T4 | Approve A and B for alpha. Hold both alive. Confirm an unauthorized cancellation fails. Commit A's cancellation twice and retry before expiry. | Provider deltas for A before, A after and B after are 1, 0, 1. A receives no data. A second live assignment for A also survives. |
| T5 | Complete an assignment, repeat its approval request and test another assignment immediately before and exactly at its deadline. | Completion is permanent. Replay never restores access. Only the pre-deadline read succeeds. |
| T6 | Interrupt the verifier and store separately. Restore service, then restart the local authority. | Zero calls during either outage. Prior cancellation survives recovery. After restart old handles fail. |
| T7 | Pause an admitted response, cancel, then release it. Separately use an unauthorized recipient. | Exactly one admitted call in the race. No late finding or raw fields appear. Wrong recipients never obtain results. |
| T8 | Inspect the trace with sentinel credentials and private payload fields present in the fixture. | Correlate calls and decision reasons. No usable handles, secrets, prompts or raw payloads appear. |
| T9 | Replay T4 offline with only the decision strategy changed to a test-only issuance snapshot. | Both allow the first read. The snapshot allows the stale read and the live policy denies it. B succeeds in both. |

Run T1–T9 on a clean checkout before claiming the offline milestone. Repeat the behavioral suite on a second runtime before claiming portability.

## Out of Scope

- Replacing an agent framework, deploying an orchestrator, or generating specialist code.
- Requiring A2A, MCP, OAuth grants, cloud accounts, Kubernetes, external storage or model calls for the first release.
- Production multi-tenant hosting, universal compatibility, sandboxing malicious host code, and recovery of already disclosed data.

## Further Notes

A later commissioning example may let a list-only agent request a review under an owner's separate approval. The requester's authority does not grant the specialist metadata access by itself. Each optional experiment must preserve the same tool-level checks.

## Persistent authorization and recovery

[PA1 · #106](https://github.com/tyree88/ephemeral-agents/issues/106) pins the existing memory behavior. Run `python3 -B -m unittest discover -s tests -p test_authorization.py -v`. Reuse [AuthorizationCases](tests/test_authorization.py) with the same worker and provider. Override `open_authority` for another backend and `restart_authority` when exclusive shutdown is required. A restart creates a new host generation. Opening another connection within a host does not.

| Check | Shared observation | Additional SQLite evidence required by [PA7](https://github.com/tyree88/ephemeral-agents/issues/112) |
| --- | --- | --- |
| T1 | One approval on identical live retry, unchanged deadline, conflict on changed scope | One committed receipt across connections and no partial grant on crash |
| T2 | Only the approved alpha read reaches the provider | Replayed scope matches both requested and approved aliases |
| T3 | Another execution cannot use a copied handle | A receipt or request key grants no access |
| T4 | Cancellation blocks A while B and unrelated assignments continue | A single committed terminal reason survives restart |
| T5 | Retry at 9 cannot extend a deadline of 10. Wrong worker precedes expiry, expiry precedes scope | Commit the first expiry transition once |
| T6 | Fail closed during outage. Both active and cancelled handles fail on restart | Verify history, fence discrepancies and require fresh authentication, key and approval |
| T7 | Pause after admission, cancel, resume. One read and zero disclosures | Permit cancellation on a competing connection during provider I/O |
| T8 | Correlate invocation and release by request ID without exposing secrets | Inspect stored events and recovery diagnostics as well |
| T9 | The test-only snapshot admits a stale read while live authorization denies it | Repeat the comparison with the live SQLite authority |

Memory loses history at restart. SQLite recovery covers one trusted host. A receipt never grants access. The host resolves identity and current state independently at invocation and release, orders transitions and mediates disclosure. [Rust decision parity](https://github.com/tyree88/ephemeral-agents/issues/118) checks individual decisions. A future Rust host must repeat these public effects and the [recovery walkthrough](https://github.com/tyree88/ephemeral-agents/issues/114) before claiming SQLite support. Keep the Python suite runnable without Cargo.

### PA3 · Atomic approval on one host

[Issue #108](https://github.com/tyree88/ephemeral-agents/issues/108) adds a [private SQLite approval fixture](_sqlite_approval.py). Run `python3 -B -m unittest discover -s tests -p test_sqlite_approval.py -v`. The host commits the assignment, owner-scoped retry mapping and versioned approval event before issuing a handle. A retry within the same host returns the original handle without extending the deadline. A new host has no live binding for that receipt.

Use a trusted local file and synthetic aliases. The database contains restricted scope and a SHA-256 digest of the retry key. A digest permits correlation and guessing of predictable keys. It is neither a secret nor a credential. Only the host may read these records. Keep keys, references, generations and journal details out of the [Rust M2 decision inputs](https://github.com/tyree88/ephemeral-agents/issues/119). PA6 verifies history at exclusive startup. The default authority remains in memory.

### PA4 · Order closure against each protected read

[Issue #109](https://github.com/tyree88/ephemeral-agents/issues/109) exercises the private fixture through the metadata tool. Run `python3 -B -m unittest discover -s tests -p test_sqlite_authorization.py -v`. Each phase matches the current row against the live execution binding and approved scope inside a separate write transaction. The provider runs outside both transactions. A committed cancellation during lookup permits one provider call and blocks release. A cancellation after authorized release cannot recall the result.

The first terminal transition and its event commit together. A denied read can still commit expiry. A failed terminal write blocks the current host. This fixture assumes one host with a trusted clock and storage and has no public startup path.

### PA5 · Commit decisions before acting

[Issue #110](https://github.com/tyree88/ephemeral-agents/issues/110) requires the private SQLite host to commit a decision for an identified assignment before provider access or release. An authorization event records permission to proceed. It cannot establish that the provider answered or the recipient received bytes. Compare provider calls and observed responses separately by request ID. Invalid clocks and early denials without a resolved assignment can still yield a local denial without a durable decision. They never permit access.

On an uncertain decision write or withdrawal, this fixture has no independent revocation store. It blocks the entire host under the lock shared by all its connections. An owner gets an error for an unconfirmed cancellation. A rolled-back active row cannot authorize a pending release, a retry, or a replacement host. A new host cannot reconstruct prior handles. This assumes a single trusted host and a functioning SQLite commit contract. [PA6](https://github.com/tyree88/ephemeral-agents/issues/111) checks history and exclusive startup in the private fixture.

Run `python3 -B -m unittest discover -s tests -p test_sqlite_authorization.py -v`. The tests inject a failed invocation insert, a silently skipped release insert, a deferred release commit failure and a failed cancellation while a provider response is pending.

### PA7 · Process exits and store parity

Run these separately on the Python host with the Python decision engine.

- Memory · `PYTHONPATH=tests python3 -B -m unittest test_authorization.AuthorizationTests -v`
- SQLite · `python3 -B -m unittest discover -s tests -p 'test_sqlite*' -v`

Both runs exercise the shared T1–T9 scenarios. SQLite adds competing connections, [exclusive startup and recovery](docs/sqlite-recovery.md), and process exits. A parent waits for a signal from inside the child's transaction manager, kills the child before or after commit and checks the database before retry. A committed receipt survives loss of the reply. A replacement host cannot reissue the handle.

Count provider entries even on failure. Compare each request ID with its committed decisions and check the worker's response separately. Process termination does not simulate power loss. A Rust decision library in a Python host still uses Python storage and worker bindings.
