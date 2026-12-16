# Bring your own agent

Your application starts the worker and decides when to stop it. A separate owner decides when that worker may read metadata. One trusted host runs the protected tool and one in-memory authority across assignments.

## Try one alpha review

From the repository root on Unix with Python 3.12, run

```sh
python3 -m unittest discover -s tests -p test_authorization.py -k ExistingAgentTests -v
```

The [contract check](../tests/test_authorization.py) starts a real [test process](../tests/scenario.py) before creating the authority. The same process makes both calls. A passing test checks these observations against the synthetic provider.

| Request for alpha | Worker receives | Additional provider calls |
| --- | --- | ---: |
| Authenticated worker presents an unissued reference | Access denied | 0 |
| Owner approves the worker for alpha and it retries with the issued reference | Only the region, east | 1 |

The provider includes a private field. Exact response equality checks that it stays private. The test also matches the provider request ID to the tool audit event. No database, model, A2A SDK or delegation launcher runs here.

## What the application connects

Use the [existing public operations](../authorization.py) on the trusted host. The application registers a region lookup that accepts a resource name. Its model has no owner operations.

1. **Bind the execution.** The host supplies a verifier to `MetadataTool(authority, verify, provider)`. It resolves a live channel to one worker alias or returns no identity. The check uses the parent’s private pipe and process liveness. The test driver simulates the application and trusted host in one parent.
2. **Approve one assignment.** The host authenticates the owner separately. The owner calls `Authority.approve` with the [example scope](../tests/approval.example.json). It binds worker A to `metadata.read` on alpha for 300 seconds with A as recipient. The trusted adapter retains the opaque handle per assignment outside model context. The test harness passes handles through its echo worker to exercise the tool directly.
3. **Invoke the tool.** The adapter supplies the handle and fixed action alongside the requested resource to `MetadataTool.invoke(channel, message)`. Only the tool calls the provider. In the PostgreSQL integration, the tool side alone holds the database reader credentials and route. The tool rechecks the channel and assignment before returning the filtered region. A later reviewer publication needs its own check.
4. **End access.** The authenticated owner uses `Authority.close` with the handle and either `cancelled` or `completed`. Expiry uses the original deadline. The application may continue running. A fresh assignment needs a new approval key. The [commissioning example](../examples/delegation/README.md) separately manages a fresh specialist per review.

## Independent process proof in the Playground

The [Playground host](../examples/example-app/runtime/host.py) uses a private Unix domain stream socket on macOS or Linux in one PID namespace. The application supervisor supplies the expected live execution to the host over a trusted registration path. Match kernel peer credentials (`SO_PEERCRED`, UID and PID) on the accepted socket to that registration while the supervisor tracks the original process lifetime. Pin a fresh alias to that connection. Check liveness at invocation and release. Retire the binding on exit or disconnect. Require fresh registration and approval on replacement, even with a reused PID.

This design assumes trusted supervision and no socket passing or inheritance by other workers. A PID alone, a shared UID, a ready message or a claimed alias cannot prove continuity. Linux peer credentials describe the connecting peer. They do not attest code or remote machines. Keep this platform choice in the example. The portable core only consumes the verifier. The private-pipe test above does not exercise this socket design.

## Acceptance coverage

The [existing tests](../tests/test_authorization.py) exercise the [T1–T9 contract](../SPEC.md#testing-decisions). The last column identifies the independent application checks. See the [walkthrough](../examples/example-app/README.md) for commands and platform limits.

| Case | Existing test (omit the `test_` prefix) | Integration follow-up |
| --- | --- | --- |
| T1 | `owner_scoped_retries` | #82 owner separation and #85 approval retries |
| T2 | `scope_and_filter` | #82 scope and #83 measured SQL reads |
| T3 | `channel_identity_is_independent_of_handle` | #82 copied reference and replacement process |
| T4 | `cancel_only_one_assignment` | #84 cancel A, preserve B and reapprove A |
| T5 | `completion_and_expiry_are_terminal` | #85 replay and deadline |
| T6 | `outage_recovery_and_restart` | #85 fail closed and recover |
| T7 | `cancellation_during_read_withholds_result`, `recipient_is_reverified` | #86 release and reviewer publication |
| T8 | `redacted_trace` | #83 request attribution and #88 sanitized evidence |
| T9 | `frozen_permissions_admit_the_stale_read` | #88 rerun the offline comparison separately from #87 live Qwen |

Follow the [milestone](https://github.com/tyree88/ephemeral-agents/milestone/5) for implementation status. The [A2A adapter](https://github.com/tyree88/ephemeral-agents/issues/20) is optional.
