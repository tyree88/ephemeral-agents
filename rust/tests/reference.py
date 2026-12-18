"""Emit synthetic decisions from the unmodified Python host for the Rust test."""

import math
import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from authorization import Authority

START = 0.25
DURATION = 10
DEADLINE = START + DURATION


def case(phase, state, worker, resource, caller, action, target, now):
    clock = START
    authority = Authority({("owner", worker, resource)}, lambda: clock)
    handle = authority.approve(
        "owner", worker=worker, recipient=worker, action="metadata.read",
        resource=resource, duration=DURATION, request_key="review",
    )
    # Reading the state directly avoids a second status() call that could
    # itself expire the assignment and conceal a difference in check order.
    assignment = authority._assignments[handle]
    if state == "missing":
        handle = "unknown"
    elif state == "expired":
        # Closing at the deadline records expiry before closure can take effect.
        clock = DEADLINE
        authority.close("owner", handle, "cancelled")
    elif state in ("cancelled", "completed"):
        authority.close("owner", handle, state)
    if state != "missing":
        assert assignment.state == state

    clock = now
    before = assignment.state
    try:
        authority.authorize(caller, handle, action, target, "test", phase)
        decision = "allow"
    except PermissionError:
        decision = "deny"
    event = authority.events[-1]
    assert event["decision"] == decision
    transition = assignment.state if before != assignment.state else "-"
    return (phase, state, worker, resource, caller, action, target, now,
            assignment.deadline, decision, event["reason"], transition)


if __name__ == "__main__":
    times = (math.nextafter(DEADLINE, -math.inf), DEADLINE, math.nextafter(DEADLINE, math.inf))
    for phase, state, *args, now in product(
        ("invoke", "release"),
        ("active", "cancelled", "completed", "expired", "missing"),
        ("worker-a", "worker-b"),
        ("alpha", "beta"),
        ("worker-a", "worker-b"),
        ("metadata.read", "metadata.write"),
        ("alpha", "beta", "alpha "),
        times,
    ):
        if state == "expired" and now < DEADLINE:
            continue  # No clock rollback after a terminal transition.
        print(*case(phase, state, *args, now), sep="\t")
