"""Isolated decisions with the same synthetic inputs in all three paths."""
import subprocess
import resource
from authorization import Assignment, Authority, Request
from workload import (CANCELLED, EXPIRE, NAMES, PENDING, REASONS, SAMPLES, SCOPE,
                      WARMUP, clock, parallel, peak_bytes, percentiles, require, schedule,
                      summary, track_engine)


REQUESTS = {t: Request("worker", "metadata.read", "alpha", "worker", t, "sample")
            for t in (1, 300)}


def prepare(k):
    duration = 1 if k == EXPIRE else 300
    grant = Assignment("owner", REQUESTS[duration], "sample", float(duration),
                       "cancelled" if k >= CANCELLED else "active")
    return grant, "worker", "metadata.read", "beta" if k == SCOPE else "alpha", (
        "release" if k == PENDING else "invoke"), 1.0


def definition(k):
    grant, worker, action, resource, phase, now = prepare(k)
    request = grant.request
    return (f"{phase.capitalize()} {worker} {action} {resource} {now} {request.worker} "
            f"{request.recipient} {request.resource} {grant.state.capitalize()} {grant.deadline}\n")


def python_host(engine, rows):
    auth = Authority(set(), lambda: 1.0, engine=engine)
    check = track_engine(auth, engine)

    def run(lane):
        samples = []
        for facts in lane:
            before = clock()
            reason = auth._evaluate(*facts)
            samples.append((clock() - before, reason))
        return samples

    inputs = [[prepare(k) for k in lane] for lane in rows]
    elapsed, samples = parallel(inputs, run)
    for k, facts, (_, reason) in zip(flatten(rows), flatten(inputs), samples, strict=True):
        state = "expired" if k == EXPIRE else "cancelled" if k >= CANCELLED else "active"
        require(reason == REASONS[k] and facts[0].state == state, "decision mismatch")
    releases = sum(row.count(PENDING) for row in rows)
    return elapsed, [ns for ns, _ in samples], check(sum(map(len, rows)) - releases, releases)


def flatten(rows):
    return (k for row in rows for k in row)


def measure(engine, lanes, executable):
    warm, measured = [schedule(lanes, size) for size in (WARMUP, SAMPLES)]
    if engine == "native":
        # The executable checks every reason and transition before exiting.
        payload = "".join(definition(k) for k in range(len(NAMES)))
        payload += "".join("".join(map(str, flatten(rows))) + "\n" for rows in (warm, measured))
        result = subprocess.run([executable, str(lanes)], input=payload, text=True,
                                stdout=subprocess.PIPE, check=True)
        first, second = result.stdout.splitlines()
        require(len(first.split()) == WARMUP + 1, "missing native warmup")
        duration, *times = map(int, second.split())
        memory = peak_bytes(resource.RUSAGE_CHILDREN)
        calls = len(times)
    else:
        python_host(engine, warm)
        duration, times, calls = python_host(engine, measured)
        memory = peak_bytes()
    report = summary(duration, times, memory)
    report["native_calls"] = calls
    report["by_case_ns"] = {
        name: percentiles(ns for k, ns in zip(flatten(measured), times, strict=True) if k == kind)
        for kind, name in enumerate(NAMES)
    }
    return report
