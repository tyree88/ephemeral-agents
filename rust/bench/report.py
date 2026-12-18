"""Validate the complete v1 run before rendering its tables."""
from fractions import Fraction
import json
from statistics import median
import sys

from run import LOADS, PAIRS, jobs
from workload import NAMES, SAMPLES, require


def distribution(values):
    require(isinstance(values, list) and len(values) == 3 and
            all(type(n) is int and n >= 0 for n in values) and
            values == sorted(values), "invalid percentiles")


def validate(row, job):
    require(tuple(row[k] for k in ("lanes", "pair", "mode", "engine")) == job,
            "wrong trial order or missing trial")
    _, _, mode, engine = job
    require(row["attempts"] == SAMPLES and row["errors"] == 0, "incomplete or failed trial")
    require(row["elapsed_ns"] > 0 and row["peak_bytes"] > 0 and
            row["per_second"] == SAMPLES * 1e9 / row["elapsed_ns"], "inconsistent metrics")
    distribution(row["all_ns"])
    if mode == "decision":
        require(set(row["by_case_ns"]) == set(NAMES), "missing case")
        for values in row["by_case_ns"].values():
            distribution(values)
        calls = SAMPLES
    else:
        counts = tuple(row[k] for k in ("reads", "delivered", "early", "withheld"))
        if mode == "protected":
            require(counts == (6500, 6000, 3500, 500), "invalid mixed run")
            distribution(row["success_ns"])
        else:
            require(counts == (10000, 0, 0, 10000) and row["success_ns"] is None,
                    "invalid cancellation run")
        distribution(row["cancel_ns"])
        calls = SAMPLES + row["reads"]
    require(row["native_calls"] == (0 if engine == "python" else calls), "wrong engine calls")


def collect(lines):
    groups = {}
    for line, job in zip(lines, jobs(), strict=True):
        row = json.loads(line)
        validate(row, job)
        lanes, _, mode, engine = job
        groups.setdefault((lanes, mode, engine), []).append(row)
    return groups


def assess(ratios, limit, minimum=False):
    require(len(ratios) == len(PAIRS), "incomplete pairs")
    misses = [i for i, ratio in zip(PAIRS, ratios, strict=True)
              if (ratio < limit if minimum else ratio > limit)]
    status = "pass" if len(misses) <= 1 else "miss" if len(misses) >= 4 else "inconclusive"
    return status, misses


def budgets(groups):
    print("| Workers | Metric | Median × | Range × | Missed pairs | Result |")
    print("| ---: | --- | ---: | ---: | --- | --- |")
    for lanes in LOADS:
        for label, mode, metric, limit, minimum in (
            ("Read p95", "protected", lambda r: r["success_ns"][1], "1.10", False),
            ("Cancel p99", "cancellation", lambda r: r["cancel_ns"][2], "1.10", False),
            ("Attempts/s", "protected", lambda r: Fraction(SAMPLES * 10**9, r["elapsed_ns"]), "0.90", True),
            ("Peak RSS", "protected", lambda r: r["peak_bytes"], "1.20", False),
        ):
            baseline = groups[lanes, mode, "python"]
            binding = groups[lanes, mode, "rust"]
            ratios = [Fraction(metric(b), metric(a)) for a, b in zip(baseline, binding, strict=True)]
            status, misses = assess(ratios, Fraction(limit), minimum)
            print(f"| {lanes} | {label} | {float(median(ratios)):.4f} | "
                  f"{float(min(ratios)):.4f}–{float(max(ratios)):.4f} | "
                  f"{', '.join(map(str, misses)) or '—'} | {status} |")


def trio(rows, field, scale, case=None):
    sets = [r[field] if case is None else r[field][case] for r in rows]
    if sets[0] is None:
        return "—"
    return " / ".join(f"{median(v[i] for v in sets) / scale:,.3f}" if scale > 1
                      else str(median(v[i] for v in sets)) for i in range(3))


def tables(groups):
    budgets(groups)
    print("\n| Measured protected work across both engines | Attempts | Refused early | Provider calls | Withheld after read | Delivered |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for mode, label in (("protected", "Incident mix"), ("cancellation", "Cancellation under contention")):
        trials = [r for (_, work, _), rows in groups.items() if work == mode for r in rows]
        fields = ("attempts", "early", "reads", "withheld", "delivered")
        counts = " | ".join(f"{sum(r[k] for r in trials):,}" for k in fields)
        print(f"| {label} | {counts} |")

    print("\n| Workers | Work | Engine | All µs | Read µs | Close µs | Attempts/s | Peak MiB |")
    print("| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for (lanes, mode, engine), rows in groups.items():
        if mode == "decision":
            continue
        print(f"| {lanes} | {mode} | {engine} | {trio(rows, 'all_ns', 1000)} | "
              f"{trio(rows, 'success_ns', 1000)} | {trio(rows, 'cancel_ns', 1000)} | "
              f"{median(r['per_second'] for r in rows):,.0f} | "
              f"{median(r['peak_bytes'] for r in rows) / 2**20:.2f} |")
    print("\n| Workers | Engine | All ns | Allow | Scope | Expiry | Cancelled | In flight | Decisions/s | Peak MiB |")
    print("| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for (lanes, mode, engine), rows in groups.items():
        if mode != "decision":
            continue
        cases = " | ".join(trio(rows, "by_case_ns", 1, case) for case in NAMES)
        print(f"| {lanes} | {engine} | {trio(rows, 'all_ns', 1)} | {cases} | "
              f"{median(r['per_second'] for r in rows):,.0f} | "
              f"{median(r['peak_bytes'] for r in rows) / 2**20:.2f} |")


if __name__ == "__main__":
    tables(collect(sys.stdin))
