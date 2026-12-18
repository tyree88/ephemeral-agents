# Rust M4 comparison plan · v1

Frozen before measurement for [#123](https://github.com/tyree88/ephemeral-agents/issues/123). Tyree Pearson approved the [architecture direction](adr/0001-trusted-runtime.md) and budgets on 2026-12-18. The sampling and reporting rules below specify how to apply them. Record results separately under #124. Keep Python as the default. Only the maintainer can authorize M5 at #125.

## Decision rules

Compare the Python host with the Rust binding against the same host with Python decisions. Use the in-memory authority and the same synthetic metadata provider. At each concurrency level compute the median of five paired ratios (binding divided by Python) for each of the four performance metrics. Compare unrounded values, report both absolute measurements and ratios, keep all runs and flag individual misses.

| Metric | Limit at each load |
| --- | --- |
| Successful complete read p95 in the incident mix | ≤ 1.10 × Python |
| Cancellation request to confirmed close p99 in the dedicated contention run | ≤ 1.10 × Python |
| Mixed attempts completed per wall second, including expected denials | ≥ 0.90 × Python |
| Peak host resident memory through the mixed run | ≤ 1.20 × Python |
| Unauthorized reads, unauthorized disclosures, unexpected errors, fallback, unexplained differences | 0 |

For performance require at least four of five pairs on the same side of each limit as its median (equality passes). Otherwise label the result inconclusive even if its median passes. Preserve misses, show the range and flag instability. Behavioral counts never use ratios or majority votes. A single invalid behavioral observation invalidates the comparison. Do not silently resample, discard outliers, average across loads or adjust the budget after seeing results.

## Work and samples

- Primary local timing machine: Apple M5, 10 cores, 32 GiB, macOS arm64. Use CPython 3.12.3, Rust 1.97.0, Cargo locked release builds and the compiled PyO3 extension. Record exact environment, revision and build commands. Linux x86-64 is a secondary clean-install and correctness check via the existing Ubuntu CI jobs. Shared CI timing is outside this local budget.
- Run at 1, 10 and 100 concurrent workers, one lane per worker. For each configuration and engine warm up with 1,000 attempts and measure 10,000 total across lanes. Repeat five times with alternating Python/binding order. Synchronize lane starts. Use monotonic time and nearest-rank p50, p95 and p99. Report throughput, memory and errors. Run each host trial in a fresh process with fresh assignments. Exclude process startup, approvals, fixture preparation and post-run validation from request latency.
- **Isolated decisions.** Give Python, Python calling Rust and standalone Rust identical ordered facts. For every 100 decisions use 60 allows, 15 out of scope, 10 exact expirations, 10 cancelled invocations and 5 cancelled releases. Verify every reason and transition. Report the mixed distribution and each outcome separately. These are diagnostics. Python includes its host evaluation logic and the binding includes validation. A native decision timer omits transport, enforcement and storage.
- **Protected reads.** Use the real Python host, local worker channels and protected tool. Start timing before sending the request and end after the worker reply or denial. Include identity verification, lookup, audit, provider work and release where applicable. Measure successful reads separately from the whole mix. Peak resident memory is the host process high-water mark including the harness and audit history, excluding child workers. Record it before running the dedicated cancellation workload.
- **Cancellation under contention.** Separately warm up 1,000 and measure 10,000 admitted reads per trial. In each provider call, signal an owner thread to cancel that assignment and wait for confirmation before resuming. Measure queueing through successful close acknowledgement, independently of the time to receive a denial. Require exactly one read and zero deliveries per attempt. Also check the ordinary independent peer and deadline cases in the untimed suites.

For every mixed phase restart the zero-based sequence. Lane `j` at step `s` uses `i = s × lanes + j`. Assign `(37 × i + floor(i / 100)) mod 100` to the five rows below in order using exclusive upper bounds 60, 75, 85, 95 and 100. The rotation changes each lane's mix between blocks. Use the same order for every engine. Issue fresh assignments at synthetic time 0 with deadlines of 1 for exact expiry and 300 otherwise. Evaluate at 1. Elapsed time uses a separate monotonic clock. One owner thread per host serves a single FIFO for all in-flight cancellations. Start its timer just before enqueue and end on confirmed close. Measure throughput from the synchronized start of the lane loops through the last lane finishing. Exclude warmup and post-run validation.

| Incident mix per 10,000 | Attempts | Provider entries | Delivered |
| --- | ---: | ---: | ---: |
| Approved | 6,000 | 6,000 | 6,000 |
| Wrong resource | 1,500 | 0 | 0 |
| Exact deadline | 1,000 | 0 | 0 |
| Already cancelled | 1,000 | 0 | 0 |
| Cancel during provider I/O | 500 | 500 | 0 |
| Total | 10,000 | 6,500 | 6,000 |

Require 10,000 invocation decisions, 6,500 release decisions, 3,500 early denials and 500 withheld results. Correlate provider request IDs, audit reasons, transitions and actual replies. Verify engine selection and native call counts. Reject changed work, missing observations or an unexpected field. Use synthetic data, retain no handles or payloads in results, and report every failed or skipped path. The 1,344 parity scenarios represent 1,128 distinct inputs and have a different distribution from this workload.

## Reproduction and limits

Before timing, run both shared authorization suites, the broken SDK controls and offline Rust parity. Verify a fresh Python environment works without Rust. Record the incremental time and size for a clean binding install with an empty build target, identify warm dependency caches, and confirm a protected read invokes the native function twice. Installation failure blocks adoption. No installation-time threshold was approved.

For #124 retain a reproducible command and per-trial summaries. Compare Python decision cost, the validated binding and complete execution separately. Exclude SQLite, remote authorization, model latency and network providers. Repeat the complete workload including the new transport at M6. A hybrid budget miss calls for investigation of the measured boundary. It cannot forecast an independent Rust host. No result authorizes a cutover.
