"""Real protected reads over one private local worker channel per lane."""
from collections import Counter, defaultdict
from concurrent.futures import Future
from queue import Queue
from threading import Thread, local

from authorization import Authority, MetadataTool
from scenario import LocalWorker, Scenario
from workers import Host
from workload import (ALLOW, CANCELLED, EXPIRE, PENDING, REASONS, SAMPLES, SCOPE,
                      WARMUP, clock, parallel, peak_bytes, percentiles, require,
                      schedule, summary, track_engine)


def prepare(auth, lab, aliases, total, dedicated):
    def issue(alias, k, i):
        handle = auth.approve(lab.owner, worker=alias, recipient=alias,
                              resource="alpha", action="metadata.read",
                              duration=1 if k == EXPIRE else 300, request_key=f"r-{total}-{i}")
        if k == CANCELLED:
            require(auth.close(lab.owner, handle, "cancelled") == "cancelled", "pre-close failed")
        return alias, k, dict(handle=handle, action="metadata.read",
                              resource="beta" if k == SCOPE else "alpha")

    lanes = len(aliases)
    return [[issue(aliases[j], k, s * lanes + j) for s, k in enumerate(row)]
            for j, row in enumerate(schedule(lanes, total, dedicated))]


def cancel_requests(queue, auth, owner):
    while (job := queue.get()) is not None:
        handle, start, ack = job
        try:
            require(auth.close(owner, handle, "cancelled") == "cancelled", "close failed")
            ack.set_result(clock() - start)
        except Exception as error:
            ack.set_exception(error)


def verify(auth, lab, waves):
    events = defaultdict(list)
    for event in auth.events:
        events[event["assignment"]].append(event)
    ids, expected_calls = set(), set()
    for work, samples in waves:
        requests = (item for row in work for item in row)
        for (alias, k, message), (_, reply, cancel) in zip(requests, samples, strict=True):
            grant = auth._assignments[message["handle"]]
            history = events.pop(grant.reference)
            # V1 issues at zero and reads at one. Check the observations
            # independently of prepare() and the eventual decision.
            duration = 1 if k == EXPIRE else 300
            require(grant.request.duration == duration and grant.deadline == duration,
                    "unexpected assignment duration or deadline")
            admitted = k in (ALLOW, PENDING)
            phases = ["approve"]
            if k == CANCELLED:
                phases.append("cancelled")
            phases.append("invoke")
            if k == PENDING:
                phases.append("cancelled")
            if admitted:
                phases.append("release")
            require([e["phase"] for e in history] == phases, "unexpected event order")
            invocation = history[phases.index("invoke")]
            target = "beta" if k == SCOPE else "alpha"
            rid = invocation["request_id"]
            require(rid and rid not in ids, "duplicate request")
            ids.add(rid)
            if admitted:
                expected_calls.add(("alpha", rid))
            for e in history:
                before_read = e["phase"] == "approve" or (k == CANCELLED and e["phase"] == "cancelled")
                require(e["time"] == (0 if before_read else 1), "unexpected event time")
                if e["phase"] in ("invoke", "release"):
                    reason = "approved" if admitted and e["phase"] == "invoke" else REASONS[k]
                    decision = "allow" if reason == "approved" else "deny"
                    require(e["request_id"] == rid and e["principal"] == alias and
                            e["approved_resource"] == "alpha" and e["requested_resource"] == target and
                            e["operation"] == "metadata.read" and e["worker"] == alias and
                            e["reason"] == reason and e["decision"] == decision, "decision mismatch")
            state = "expired" if k == EXPIRE else "cancelled" if k >= CANCELLED else "active"
            require(grant.state == state, "state mismatch")
            require(reply == ({"region": "east"} if k == ALLOW else None), "reply mismatch")
            require((cancel is not None) == (k == PENDING), "missing or extra cancellation")
    require(not events and Counter(lab.calls) == Counter(expected_calls), "unequal work")


def measure(engine, lanes, dedicated):
    lab, host = Scenario(), Host(lambda _: LocalWorker())
    aliases = [f"worker-{j}" for j in range(lanes)]
    permissions = {(lab.owner, alias, "alpha") for alias in aliases}
    # Register beta for audit attribution without granting it to any lane.
    permissions.add((lab.owner, "unused", "beta"))
    auth = Authority(permissions, lab.clock, engine=engine)
    check = track_engine(auth, engine)
    context, queue = local(), Queue()

    def provider(resource, request_id):
        result = lab.metadata(resource, request_id)
        if context.kind == PENDING:
            ack = Future()
            queue.put((context.handle, clock(), ack))
            context.cancel = ack.result(timeout=15)
        return result

    tool = MetadataTool(auth, host.verify, provider)

    def run(row):
        samples = []
        for alias, k, message in row:
            context.kind, context.handle, context.cancel = k, message["handle"], None
            worker = host.worker(alias)
            before = clock()
            try:
                reply = worker.invoke(tool, message)
            except PermissionError:
                reply = None
            samples.append((clock() - before, reply, context.cancel))
        return samples

    warm, measured = [prepare(auth, lab, aliases, size, dedicated) for size in (WARMUP, SAMPLES)]
    lab.now = 1
    owner = Thread(target=cancel_requests, args=(queue, auth, lab.owner))
    owner.start()
    try:
        for alias in aliases:
            host.start(alias)
        _, initial = parallel(warm, run)
        check(WARMUP, len(lab.calls))
        start = len(lab.calls)
        duration, samples = parallel(measured, run)
        memory = peak_bytes()
        reads = len(lab.calls) - start
        native = check(SAMPLES, reads)
    finally:
        queue.put(None)
        owner.join()
        host.close()

    verify(auth, lab, [(warm, initial), (measured, samples)])
    success = [ns for ns, reply, _ in samples if reply is not None]
    cancels = [delay for _, _, delay in samples if delay is not None]
    report = summary(duration, [ns for ns, _, _ in samples], memory)
    return dict(report, native_calls=native, reads=reads, delivered=len(success),
                early=SAMPLES - reads, withheld=len(cancels),
                success_ns=percentiles(success) if success else None,
                cancel_ns=percentiles(cancels))
