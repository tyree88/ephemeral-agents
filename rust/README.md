# Portable metadata authorization

[Rust M1](https://github.com/tyree88/ephemeral-agents/milestone/8) compares one decision at a time with [Authority.authorize](../authorization.py). The library uses only Rust core. The default Python tool remains independent of Rust.

See the [M4 results and reproduction steps](../docs/rust-m4-results.md) for isolated decision timings, protected reads, cancellation under contention and clean installation. Run `python3 -B rust/bench/report.py < rust/bench/m4-v1.jsonl` from the repository root to check the published comparison without a Rust installation.

## Reproduce from the repository root

Use stable Rust with Cargo, rustfmt and Clippy. The comparison also requires Python 3.12 on the path as `python3`.

```sh
cargo test --manifest-path rust/Cargo.toml --locked --offline --lib
cargo test --manifest-path rust/Cargo.toml --locked --offline --test parity
python3 -B -m unittest discover -s tests -v
```

The [parity test](tests/parity.rs) compares the outcome, restricted reason and change to assignment state for all **1,344 Python scenarios**. It separately checks the **1,128 distinct inputs** passed to Rust after parsing the [reference rows](tests/reference.py). The matrix covers invocation and release, five assignment conditions, two workers, two buckets, changed operations, an ambiguous target and the adjacent floating-point values around the deadline.

| Assignment | Python scenarios | Distinct Rust inputs | Comparisons per input |
| --- | ---: | ---: | ---: |
| Present | 1,056 | 1,056 | 1 |
| Missing | 288 | 72 | 4 |

When the handle is unknown, Rust receives `None`. The two approved workers and two approved resources in the Python setup produce the same decision input for each fixed request. All four comparisons still run. Run `python3 -B rust/tests/reference.py` to inspect the rows without handles or provider data.

To challenge the comparison, change `>=` to `>` at the deadline in a disposable copy of [the library](src/lib.rs). The parity test must fail at exactly 10.25 seconds with a Rust allow and a Python expiry denial.

Check each coverage guard in a fresh disposable copy and rerun the parity test.

- Replace the target `"alpha "` with `"alpha"` in the Python generator. The 1,344 rows now contain only 896 distinct scenarios. The test must reject a duplicate reference input.
- In the Rust test's `Input` construction, replace `resource: target,` with `resource: if assignment.is_none() { "alpha" } else { target },`. All reference rows remain distinct and all decisions still agree. The test must detect only 24 distinct missing-assignment inputs where it expects 72.

## Run the protected tool with Rust

[M2](https://github.com/tyree88/ephemeral-agents/milestone/9) adds a private [PyO3 extension](python/src/lib.rs) for the trusted Python host. From the repository root, use Python 3.12 and stable Rust. The first build downloads maturin and the locked Cargo dependencies. Reinstall after changing either Rust crate.

```sh
python3 -m venv .venv
.venv/bin/python -B -m unittest discover -s tests -p test_authorization.py -v
.venv/bin/python -m pip install --no-deps ./rust/python
.venv/bin/python -B -m unittest discover -s tests -p rust_binding_suite.py -v
```

Select the engine once when constructing the authority. Workers keep the same protected tool interface.

```python
authority = Authority(permissions, clock, engine="rust")
tool = MetadataTool(authority, host.verify, provider)
```

The [binding suite](../tests/rust_binding_suite.py) runs the shared authorization cases with two local worker processes and a synthetic provider. It also records the compiled function's inputs and outputs in tests. A successful read must reach Rust twice and return only the selected field. In the paused read, Rust sees an active assignment on invocation and a cancelled assignment on release. The provider runs once and the worker gets a generic denial.

The host passes the phase, verified alias or `None`, requested action and resource, current time, and either `None` or the tuple `(worker, recipient, resource, state, deadline)`. Rust returns `(reason, expire)`. Python validates the response and applies any expiry under the same lock as the lookup and audit event. Handles, retry keys, credentials and provider output stay in the host.

A missing extension prevents Rust startup. A binding error or invalid response denies that phase without a Python retry. Before acting on an approval, the host checks that it agrees with the live caller, scope, state and deadline. Both engines reject nonfinite time on an active read and record an unavailable timestamp as `null`. Specialist `launch` and `bind` continue to use Python.

## Decision contract

The trusted host verifies the channel and supplies the caller, phase, requested action and exact resource. It resolves the handle to a current metadata read assignment or supplies `None` for an unknown handle. The host supplies finite seconds on the same clock for both time values. Verification or state outages must block access at the host.

1. Reject an unknown assignment. At release, check the recipient before the worker. Both phases check the worker before considering expiry.
2. Preserve the first terminal state. When an active assignment reaches its deadline, return `Deny` with `Expired` and `Some(Transition::Expire)`. An already expired assignment has no new transition.
3. Match `metadata.read` and the approved resource exactly. Only `Allow` admits the specific phase. Keep denial details inside the host.

The Rust tests separately check invalid host inputs that fall outside the reference comparison. Nonfinite time cannot admit an active request. Malformed approved aliases or a recipient different from the worker cannot grant access.

## Where the host is still required

Serialize lookup, evaluation, transition and decision recording with cancellation. Release the lock for provider I/O. Verify identity again and load current state for release. A read admitted at 15 seconds and cancelled at 20 must see `Cancelled` at 25. Reusing the original active facts at 25 would still yield `Allow`. The [native test](src/tests.rs) demonstrates both outcomes.

The [shared Python suite](../tests/test_authorization.py) covers approval retries, audit redaction, channel binding, cancellation, late release and outages (PFL-008 through PFL-013). Separate CI jobs check decision parity and the optional binding. Python still enforces access to the provider.

## Try the broken SDK

In [M3](https://github.com/tyree88/ephemeral-agents/milestone/10), a [test client](../tests/test_broken_sdk.py) runs in a separate process. It caches its original request, keeps claiming approval and accepts every reply. The host pauses a read after the provider has generated a fresh marker for the permitted field. The owner cancels the assignment, then the host resumes the read. The client sends the exact reply bytes back to the test.

Run the Python version from the repository root. For the second command, [install the optional binding](#run-the-protected-tool-with-rust) first.

```sh
python3 -B -m unittest discover -s tests -p test_broken_sdk.py -v
.venv/bin/python -B -m unittest discover -s tests -p rust_binding_suite.py -k BrokenSDK -v
```

| Host behavior during cancellation | Provider reads for the request | What the client receives |
| --- | ---: | --- |
| Test-only control trusts the cached approval at release | 1 | The fresh marker |
| Protected tool checks live authority at release | 1 | Only `Access denied` |

The tests inspect the bytes before checking the restricted audit reason. An independently approved peer still reads successfully. A copied handle, changed resource, attempted override or cancelled retry adds zero reads. Losing identity or authority after admission withholds the result. The Rust test also observes the compiled function receiving active and cancelled state in sequence.

The synthetic provider uses a temporary file on macOS or Linux. The host opens it after the clients start, removes its directory entry and retains the open descriptors. The client tries the original pathname and a readable decoy. This checks the fixture's file access boundary. Production deployments still need independent controls over credentials, other routes and host privileges. These tests use in-memory authority. [Persistent Authorization and Recovery](https://github.com/tyree88/ephemeral-agents/milestone/7) tracks SQLite verification separately.

To challenge the tests in a disposable copy, remove `check("release")` from [MetadataTool.invoke](../authorization.py) and rerun the two commands. The protected client test must fail on disclosed bytes. In a fresh copy, remove `self.path.unlink()` from the test fixture. The direct access test must detect the exposed file. Neither control is available through the application API.
