# Portable metadata authorization

[Rust M1](https://github.com/tyree88/ephemeral-agents/milestone/8) compares one decision at a time with [Authority.authorize](https://github.com/tyree88/ephemeral-agents/blob/580897427b910ac33ffe647afb93268afeb40f95/authorization.py#L111). The library uses only Rust core. The Python tool has no Rust dependency.

## Reproduce from the repository root

Use stable Rust with Cargo, rustfmt and Clippy. The comparison also requires Python 3.12 on the path as `python3`.

```sh
cargo test --manifest-path rust/Cargo.toml --locked --offline --lib
cargo test --manifest-path rust/Cargo.toml --locked --offline --test parity
python3 -B -m unittest discover -s tests -v
```

The [parity test](tests/parity.rs) runs the [Python reference](tests/reference.py) once. It compares 1,344 synthetic cases across both phases, five assignment conditions, two workers, two buckets, changed operations, an ambiguous target and the adjacent floating-point values around the deadline. It compares the outcome, restricted reason and change to assignment state. Run `python3 -B rust/tests/reference.py` to inspect the tab-separated rows. No handles or provider data appear in them.

To challenge the comparison, change `>=` to `>` at the deadline in a disposable copy of [the library](src/lib.rs). The parity test must fail at exactly 10.25 seconds with a Rust allow and a Python expiry denial.

To check coverage in a separate copy, replace the target `"alpha "` with `"alpha"` in the Python generator. This still emits 1,344 rows but only 896 distinct inputs. The comparison must reject the duplicate, even when both implementations agree.

## Decision contract

The trusted host verifies the channel and supplies the caller, phase, requested action and exact resource. It resolves the handle to a current metadata read assignment or supplies `None` for an unknown handle. The host supplies finite seconds on the same clock for both time values. Verification or state outages must block access at the host.

1. Reject an unknown assignment. At release, check the recipient before the worker. Both phases check the worker before considering expiry.
2. Preserve the first terminal state. When an active assignment reaches its deadline, return `Deny` with `Expired` and `Some(Transition::Expire)`. An already expired assignment has no new transition.
3. Match `metadata.read` and the approved resource exactly. Only `Allow` admits the specific phase. Keep denial details inside the host.

The Rust tests separately check invalid host inputs that fall outside the reference comparison. Nonfinite time cannot admit an active request. Malformed approved aliases or a recipient different from the worker cannot grant access.

## Where the host is still required

Serialize lookup, evaluation, transition and decision recording with cancellation. Release the lock for provider I/O. Verify identity again and load current state for release. A read admitted at 15 seconds and cancelled at 20 must see `Cancelled` at 25. Reusing the original active facts at 25 would still yield `Allow`. The [native test](src/tests.rs) demonstrates both outcomes.

The [Python suite](../tests/test_authorization.py) continues to cover approval retries, audit redaction, channel binding, cancellation, late release and outages (PFL-008 through PFL-013). The separate Rust job checks decision parity and expiry ordering (PFL-014, PFL-056). Native bindings, runtime enforcement through Rust and performance comparisons remain future work.
