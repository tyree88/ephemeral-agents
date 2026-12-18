"""Frozen M4 v1 inputs and timing helpers. Synthetic data only."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from inspect import isbuiltin
from itertools import count
from math import ceil
import resource
import sys
from threading import Barrier
from time import perf_counter_ns as clock

WARMUP, SAMPLES = 1_000, 10_000
ALLOW, SCOPE, EXPIRE, CANCELLED, PENDING = range(5)
NAMES = ("allow", "scope", "expiry", "cancelled", "in_flight")
REASONS = ("approved", "outside_assignment", "expired", "cancelled", "cancelled")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def track_engine(auth, engine):
    """Count completed compiled evaluations, including during warmup."""
    require(auth._engine == engine, "wrong engine")
    if engine == "python":
        require(not hasattr(auth, "_native_evaluate"), "unexpected extension")
        return lambda expected: 0
    evaluate = auth._native_evaluate
    require(isbuiltin(evaluate) and evaluate.__module__.split(".")[0] == "_ephemeral_authorization",
            "expected compiled evaluator")
    calls = count()

    def measured(*args):
        answer = evaluate(*args)
        next(calls)
        return answer

    def check(expected):
        nonlocal calls
        actual = next(calls)
        calls = count()
        require(actual == expected, "native call count mismatch")
        return actual

    auth._native_evaluate = measured
    return check


def schedule(lanes, total, dedicated=False):
    def kind(i):
        if dedicated:
            return PENDING
        slot = (37 * i + i // 100) % 100
        return sum(slot >= bound for bound in (60, 75, 85, 95))

    rows = [[kind(i) for i in range(j, total, lanes)] for j in range(lanes)]
    counts = Counter(k for row in rows for k in row)
    mix = (0, 0, 0, 0, 100) if dedicated else (60, 15, 10, 10, 5)
    require(total % 100 == total % lanes == 0, "incomplete block")
    require([counts[k] for k in range(5)] == [p * total // 100 for p in mix], "wrong mix")
    return rows


def parallel(work, loop):
    starts = []
    barrier = Barrier(len(work), action=lambda: starts.append(clock()), timeout=30)

    def run(row):
        barrier.wait()
        results = loop(row)
        return clock(), results

    with ThreadPoolExecutor(len(work)) as pool:
        runs = list(pool.map(run, work))
    elapsed = max(end for end, _ in runs) - starts[0]
    return elapsed, [value for _, row in runs for value in row]


def peak_bytes(who=resource.RUSAGE_SELF):
    peak = resource.getrusage(who).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def percentiles(samples):
    ordered = sorted(samples)
    return [ordered[ceil(len(ordered) * p / 100) - 1] for p in (50, 95, 99)]


def summary(duration, times, memory):
    require(len(times) == SAMPLES and duration > 0 and memory > 0, "missing observations")
    return dict(attempts=len(times), elapsed_ns=duration, peak_bytes=memory,
                per_second=len(times) * 1e9 / duration, all_ns=percentiles(times), errors=0)
