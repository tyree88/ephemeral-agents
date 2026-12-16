# Would the PostgreSQL tests catch a broken safeguard?

All seven deliberate changes failed at the expected assertion. The most revealing case was worker identity. The recipient check still blocked delivery, so every denial looked correct. PostgreSQL counted **three reads where zero were allowed**. That is why the tests measure both delivery and database activity (PFL-022).

## Local results

Each run used a disposable copy, one changed behavior and a fresh Docker fixture with synthetic records. The first six used [6bdbdfa](https://github.com/tyree88/ephemeral-agents/tree/6bdbdfa5f38d32abab7ff1b9cd307cecd8e7c468). The last used the same implementation with the new reapproval test. Only an assertion failure in the targeted test counted. Setup errors and skips would leave the result unresolved.

| Deliberate change | Test that failed | Observed failure |
| --- | --- | --- |
| Treat cancelled assignments as active | [test_live_access](test_postgres.py#L66) | The cancelled handle still returned a result. |
| Ignore the resource when checking scope | [test_live_access](test_postgres.py#L62) | An alpha approval allowed beta. |
| Skip worker matching at invocation while retaining the recipient check | [test_identity](test_postgres.py#L50) | The lookup counter reached 3 instead of 0. |
| Ignore the deadline | [test_expiry](test_postgres.py#L81) | The read succeeded at exactly 300 seconds. |
| Skip the check before releasing the result | [test_cancel_before_release](test_postgres.py#L95) | The tool returned data after cancellation during the lookup. |
| Join workers to the fixture’s private database network | [test_isolation](test_postgres.py#L34) | The worker opened a TCP connection to PostgreSQL. This probe tests reachability only. |
| Reopen previous handles on approval for the same worker and resource | [test_fresh_approval_keeps_cancelled_handle_denied](test_postgres.py#L135) | Replaying the cancelled handle succeeded after the fresh read. |

## Reverse flow

With the safeguards intact, the same worker requested alpha five times. The database read counts below are per request.

| Request | Result | Reads |
| --- | --- | ---: |
| Before approval | Denied | 0 |
| Original approval | East | 1 |
| After cancellation | Denied | 0 |
| Fresh approval | East | 1 |
| Original handle again | Denied | 0 |

Run `examples/postgres/run.sh` from the repository root to check the intact behavior. All eight direct tests passed locally. The deliberate changes were manual experiments separate from CI. The live model walkthrough also demonstrated fresh access after cancellation. The direct test adds the final replay.
