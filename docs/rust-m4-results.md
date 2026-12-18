# Rust M4 · Protected read comparison

[Issue #124](https://github.com/tyree88/ephemeral-agents/issues/124) · [Approved plan](rust-m4-comparison.md) · [Architecture decision](adr/0001-trusted-runtime.md) · [All 105 trial summaries](../rust/bench/m4-v1.jsonl)

**Ten performance comparisons passed and two are inconclusive.** All observed authorization outcomes matched. The results leave the overall budget unproven. Python remains the default. [#125](https://github.com/tyree88/ephemeral-agents/issues/125) is open for a maintainer decision.

Both paths use the Python host for live identity, assignment state, cancellation, provider calls, audit and release. Only the decision engine changes. Standalone Rust completed more isolated decisions per second at every load. Calling it through the validated Python binding lost that advantage. The experiment cannot predict the cost or trust properties of a separate Rust process.

## Where the decision is uncertain

- **One worker, successful read p95.** The paired median was 1.1357× against a 1.10× ceiling. Only two pairs met the limit. Pairs 2, 3 and 4 missed, with roughly 4.8–9.4 µs of added latency per p95 observation.
- **Ten workers, cancellation p99.** The paired median was 1.0939× against 1.10×. Three pairs met it. Pairs 2 and 5 missed at 1.1847× and 1.1310×.
- **Absolute delay deserves attention.** At 100 workers, p99 close time in the *mixed* run was about 89 ms for both paths. In the *dedicated* cancellation run it was about 10 ms. The different arrival patterns share one owner queue. These measurements include scheduling and lock contention and do not isolate the cause. Only the dedicated run determines the budget. A committed cancellation withheld the pending result in both runs. Time waiting for the close to commit still matters.

### Paired ratios

Binding divided by Python, five pairs per load. Read p95 and dedicated close p99 must be at most 1.10×, throughput at least 0.90× and mixed peak resident memory at most 1.20×. Four or five pairs on the same side determine a pass or miss. A split of three and two is inconclusive. Each row uses the median of the **individual paired ratios** before rounding. Dividing the separate absolute medians below can give a different answer.

| Workers | Metric | Median × | Range × | Missed pairs | Result |
| ---: | --- | ---: | ---: | --- | --- |
| 1 | Read p95 | 1.1357 | 0.9630–1.2404 | 2, 3, 4 | inconclusive |
| 1 | Cancel p99 | 0.9628 | 0.8879–1.0348 | — | pass |
| 1 | Attempts/s | 0.9631 | 0.8508–1.0187 | 2 | pass |
| 1 | Peak RSS | 1.0230 | 1.0089–1.0328 | — | pass |
| 10 | Read p95 | 1.0321 | 0.9696–1.2457 | 2 | pass |
| 10 | Cancel p99 | 1.0939 | 0.9917–1.1847 | 2, 5 | inconclusive |
| 10 | Attempts/s | 0.9836 | 0.9064–1.0111 | — | pass |
| 10 | Peak RSS | 1.0268 | 1.0171–1.0296 | — | pass |
| 100 | Read p95 | 0.9498 | 0.7955–1.1047 | 1 | pass |
| 100 | Cancel p99 | 0.9314 | 0.7171–1.1598 | 4 | pass |
| 100 | Attempts/s | 1.0140 | 0.9629–1.1104 | — | pass |
| 100 | Peak RSS | 1.0338 | 1.0235–1.2068 | 1 | pass |

## Authorization checks

There were 450,000 isolated decisions and 600,000 protected attempts, excluding warmups. All 105 trials completed. No skipped trials, discrepancies, unexpected provider calls, unauthorized disclosures, silent fallback or unexpected errors were observed.

| Measured protected work across both engines | Attempts | Refused early | Provider calls | Withheld after read | Delivered |
| --- | ---: | ---: | ---: | ---: | ---: |
| Incident mix | 300,000 | 105,000 | 195,000 | 15,000 | 180,000 |
| Cancellation under contention | 300,000 | 0 | 300,000 | 300,000 | 0 |

Each protected attempt used a fresh assignment. The harness checked event order, actor, worker, operation, requested and approved resource, request ID, reason, decision, final state, provider calls and the worker's actual reply. Both host paths count completions by phase with one wrapper, on the Python evaluator or the compiled function. The binding recorded 16,500 calls per mixed trial and 20,000 per dedicated trial. Expected denials are successful test outcomes. The isolated executable checks the five full input definitions before timing, then every answer and transition.

The [broken SDK controls](../rust/README.md#try-the-broken-sdk) ran separately on both engines. A deliberately stale control disclosed the marker. With protected execution, cancellation during the read allowed one provider entry and withheld the result, and the independent peer succeeded. The offline parity suite checked 1,344 scenarios comprising 1,128 distinct inputs. These checks cover local synthetic cases. They establish neither durable recovery nor independent publication. [SQLite recovery](sqlite-recovery.md) has separate evidence.

## Absolute measurements

Each triplet gives nearest-rank **p50 / p95 / p99**. Each value is the median of five trial statistics. Each trial warmed up with 1,000 attempts and measured 10,000 across synchronized lanes. Odd pairs ran Python first and even pairs ran the binding first. The native diagnostic followed each isolated pair. A fresh process ran each trial.

### Protected reads and cancellations

`python` and `rust` label the engines in the Python host. **All** includes reply or denial over local process channels. **Read** covers the 6,000 successful replies only. **Close** covers 500 mixed or 10,000 dedicated cancellations from just before enqueue through confirmed close. Memory measures the host high-water mark including harness, fixtures, warmup and audit history, excluding child processes. The dedicated run uses a separate host.

| Workers | Work | Engine | All µs | Read µs | Close µs | Attempts/s | Peak MiB |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | protected | python | 29.042 / 43.542 / 61.500 | 28.792 / 39.042 / 57.458 | 7.333 / 15.750 / 17.625 | 31,890 | 56.22 |
| 1 | protected | rust | 31.666 / 44.459 / 64.167 | 31.833 / 40.500 / 60.458 | 7.542 / 15.583 / 23.417 | 30,125 | 57.56 |
| 1 | cancellation | python | 37.833 / 53.959 / 71.000 | — | 5.250 / 9.292 / 15.666 | 25,090 | 61.23 |
| 1 | cancellation | rust | 40.625 / 55.959 / 78.875 | — | 5.250 / 8.666 / 15.084 | 23,397 | 63.08 |
| 10 | protected | python | 589.958 / 1,067.375 / 1,384.417 | 656.125 / 1,043.166 / 1,311.333 | 268.125 / 535.000 / 794.709 | 16,105 | 56.52 |
| 10 | protected | rust | 598.833 / 1,082.667 / 1,384.125 | 657.416 / 1,052.000 / 1,318.417 | 265.583 / 525.542 / 756.167 | 15,783 | 58.03 |
| 10 | cancellation | python | 787.625 / 1,116.958 / 1,388.458 | — | 333.667 / 514.958 / 593.708 | 12,214 | 62.38 |
| 10 | cancellation | rust | 798.667 / 1,188.291 / 1,641.542 | — | 338.459 / 528.875 / 655.584 | 11,841 | 63.66 |
| 100 | protected | python | 3,472.083 / 15,222.458 / 77,696.292 | 4,049.584 / 8,527.583 / 10,481.000 | 58,664.459 / 86,851.958 / 89,206.459 | 13,904 | 60.22 |
| 100 | protected | rust | 3,332.583 / 14,229.292 / 78,152.042 | 3,886.958 / 8,331.375 / 9,346.750 | 59,703.959 / 86,419.792 / 88,890.667 | 13,906 | 61.92 |
| 100 | cancellation | python | 9,600.250 / 10,907.875 / 12,125.500 | — | 9,028.417 / 10,167.000 / 10,569.750 | 9,911 | 66.45 |
| 100 | cancellation | rust | 9,706.500 / 10,293.542 / 12,206.208 | — | 9,152.166 / 9,642.334 / 10,301.625 | 10,177 | 67.88 |

### Isolated decisions

`native` uses the standalone Rust evaluator. `rust` includes the binding, host validation and application of any expiry. Python and the binding use CPython threads. The native executable uses Rust threads. The timing calls, result collection, thread scheduling and Python interpreter all influence the diagnostics. Native peak memory covers the executable only. Python peak memory includes the harness.

| Workers | Engine | All ns | Allow | Scope | Expiry | Cancelled | In flight | Decisions/s | Peak MiB |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | python | 208 / 250 / 292 | 208 / 250 / 292 | 209 / 250 / 292 | 209 / 250 / 333 | 208 / 250 / 291 | 208 / 250 / 333 | 3,539,823 | 25.86 |
| 1 | rust | 375 / 458 / 1166 | 375 / 458 / 1208 | 333 / 375 / 917 | 417 / 459 / 792 | 375 / 417 / 1125 | 375 / 417 / 1125 | 2,107,038 | 26.95 |
| 1 | native | 0 / 42 / 42 | 0 / 42 / 42 | 0 / 42 / 42 | 0 / 42 / 42 | 0 / 42 / 42 | 0 / 42 / 42 | 24,628,055 | 3.34 |
| 10 | python | 208 / 250 / 333 | 208 / 250 / 333 | 208 / 291 / 334 | 209 / 292 / 375 | 208 / 250 / 292 | 208 / 250 / 334 | 3,280,123 | 25.97 |
| 10 | rust | 375 / 459 / 958 | 416 / 500 / 958 | 333 / 417 / 1041 | 417 / 541 / 833 | 375 / 458 / 625 | 375 / 459 / 1083 | 2,013,169 | 27.06 |
| 10 | native | 41 / 42 / 42 | 41 / 42 / 42 | 41 / 42 / 42 | 41 / 42 / 42 | 41 / 42 / 42 | 41 / 42 / 42 | 82,107,873 | 3.59 |
| 100 | python | 250 / 292 / 417 | 250 / 292 / 417 | 250 / 292 / 417 | 250 / 333 / 417 | 209 / 292 / 375 | 250 / 292 / 416 | 2,415,945 | 29.69 |
| 100 | rust | 417 / 583 / 1042 | 417 / 583 / 1125 | 334 / 459 / 1125 | 458 / 625 / 917 | 416 / 541 / 875 | 375 / 500 / 917 | 1,638,360 | 30.45 |
| 100 | native | 41 / 42 / 83 | 41 / 42 / 83 | 41 / 42 / 83 | 41 / 42 / 42 | 41 / 42 / 83 | 41 / 42 / 42 | 19,869,221 | 5.28 |

**Timer limit.** The native single-worker p50 recorded zero in four trials. A separate control timing 10,000 back-to-back Rust `Instant` reads returned 6,664 zeros, a minimum positive interval of 41 ns and a p95 of 42 ns. Zero means the clock could not resolve that interval. Use whole-loop throughput for the directional comparison. At one worker the median rates were 24.63 million decisions/s native, 3.54 million Python and 2.11 million through the binding. No latency speedup factor can be inferred from the zero samples.

## Environment and installation

Measured 2026-12-18 UTC on Apple M5, 10 logical cores, 32 GiB, macOS 26.6.2 (25G83), arm64, CPython 3.12.3, rustc 1.97.0 (2d8144b78), Cargo 1.97.0, locked release builds, PyO3 and maturin 1.16.0. [Timed revision bd66a49](https://github.com/tyree88/ephemeral-agents/commit/bd66a49b6c8968c89d164e8bdcc2ea0fe74da729) uses the host and library from [frozen baseline ae302bd](https://github.com/tyree88/ephemeral-agents/commit/ae302bddebb4ccf853b671a76c3577086e436e5c). The binding was installed from that baseline. The timed revision adds the runner and Rust example. Smoke checks preceded the full run. All five official pairs were retained, with no extra sampling or budget changes.

| Local install | Fresh venv | Build and install | Wheel bytes | Increase in environment bytes |
| --- | ---: | ---: | ---: | ---: |
| Before timing | 1.4010 s | 7.4915 s | 197,261 | 505,756 |
| Reproduction check after timing | 1.2287 s | 7.2585 s | 197,259 | 505,769 |

Each install used a fresh virtual environment and empty Cargo target, existing toolchains and available dependency caches. The Python authorization suite ran first without the extension. Size counts regular files excluding symlinks, after versus before installation. Build time excludes environment creation and tests. Cold toolchain installation, network fetch cost and a packaging threshold were outside the plan. Linux CI covers correctness and binding installation only.

## Reproduce

Run from the repository root with Python 3.12, stable Rust, access to build dependencies and capacity for 100 local worker processes. A new temporary directory keeps build outputs and timing summaries separate. Any failed check invalidates the comparison.

```sh
set -e
out=$(mktemp -d)
export CARGO_TARGET_DIR="$out/install-target"
python3 -B rust/bench/install.py "$out" > "$out/install.json"
cat "$out/install.json"
export PATH="$out/venv/bin:$PATH"
python -B -m unittest discover -s tests -p rust_binding_suite.py
python -B -m unittest discover -s tests -p test_broken_sdk.py
cargo test --manifest-path rust/Cargo.toml --locked --offline --release
python3 -B -m unittest discover -s tests -v
cargo build --manifest-path rust/Cargo.toml --locked --offline --release --example decisions
python -B -m unittest discover -s rust/bench -v
python -B rust/bench/run.py > "$out/results.jsonl"
python -B rust/bench/report.py < "$out/results.jsonl"
```

To check the published tables without building Rust, run `python3 -B rust/bench/report.py < rust/bench/m4-v1.jsonl`. The summaries retain counts, times, throughput and peak bytes. They omit handles, raw audit records and provider payloads. The [controls](../rust/bench/test_benchmark.py) reject missing work, incorrect phase counts, unapproved replies, unequal provider calls, altered resources and incomplete pairs.

The synthetic provider runs locally with memory authority. No models, network providers, SQLite timings, remote authorization, SDK-language portability tests or separate Rust host were included. Transferring protected execution would change the process boundary. Repeat the comparison with that transport if the maintainer elects to proceed.

### Timer control

Run this diagnostic separately to check for unresolved intervals. It never changes the timing samples or the budget.

```sh
out=$(mktemp -d)
rustc -O -o "$out/ticks" - <<'RS'
use std::time::Instant;
fn main() {
    let mut ns: Vec<_> = (0..10_000).map(|_| Instant::now().elapsed().as_nanos()).collect();
    ns.sort_unstable();
    println!("zero={} min_positive={} p50={} p95={} p99={}",
        ns.iter().filter(|&&n| n == 0).count(),
        ns.iter().find(|&&n| n > 0).unwrap(), ns[4999], ns[9499], ns[9899]);
}
RS
"$out/ticks"
```
