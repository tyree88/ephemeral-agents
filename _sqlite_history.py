"""Replay the private v1 journal without creating any live authority."""

import json
import math
import re

from authorization import Request


def require(ok):
    if not ok:
        raise ValueError("Inconsistent authorization history")


def _unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def _approval(snapshot, ref, now):
    require(snapshot["reference"] == ref and re.fullmatch("[a-f0-9]{24}", ref))
    require(re.fullmatch("[a-f0-9]{32}", snapshot["generation"]))
    require(re.fullmatch("[a-f0-9]{64}", snapshot["key_hash"]))
    require(snapshot["state"] == "active" and snapshot["worker"] == snapshot["recipient"])
    Request(snapshot["worker"], snapshot["action"], snapshot["resource"], snapshot["recipient"], snapshot["duration"], "check")
    require(type(snapshot["owner"]) is str and snapshot["owner"])
    require(math.isfinite(snapshot["deadline"]) and snapshot["deadline"] == now + snapshot["duration"] > now)


def _decision(snapshot, assignment, phase, now, pending, seen):
    require(snapshot["kind"] == "authorization" and snapshot["phase"] == phase and snapshot["time"] == now)
    require(snapshot["assignment"] == assignment["reference"] and snapshot["worker"] == assignment["worker"])
    require(snapshot["operation"] == assignment["action"] and snapshot["approved_resource"] == assignment["resource"])
    key = snapshot["request_id"]
    require(re.fullmatch("[a-f0-9]{24}", key))
    reason = snapshot["reason"]
    allowed = reason == "approved"
    require(snapshot["decision"] == ("allow" if allowed else "deny"))
    # A binding failure may deny independently of identity or state.
    if reason != "authority_unavailable":
        if snapshot["principal"] != assignment["worker"]:
            require(reason == ("wrong_worker" if phase == "invoke" else "wrong_recipient"))
        elif assignment["state"] != "active":
            require(reason == assignment["state"])
        else:
            require(now < assignment["deadline"])
            # The raw requested action is intentionally redacted. A matching
            # resource alone cannot rule out assignment denied out-of-scope action.
            require(allowed or reason == "outside_assignment")
            if allowed:
                require(snapshot["requested_resource"] == assignment["resource"])
    if phase == "invoke":
        require(key not in seen)
        seen.add(key)
        if allowed:
            pending[key] = assignment["reference"]
    else:
        require(pending.pop(key, None) == assignment["reference"])


def replay(db):
    facts, pending, seen = {}, {}, set()
    revision = 0
    for event in db.execute("SELECT * FROM events ORDER BY revision"):
        revision += 1
        require(event["revision"] == revision and event["version"] == 1)
        require(re.fullmatch("[a-f0-9]{32}", event["event_id"]))
        ref, phase, now = event["reference"], event["phase"], event["recorded_at"]
        require(math.isfinite(now))
        snapshot = json.loads(event["snapshot"], object_pairs_hook=_unique)
        if phase == "approve":
            require(ref not in facts)
            _approval(snapshot, ref, now)
            facts[ref] = snapshot
            continue
        assignment = facts[ref]
        require(snapshot["generation"] == assignment["generation"])
        if phase in ("invoke", "release"):
            _decision(snapshot, assignment, phase, now, pending, seen)
        else:
            require(phase in ("cancelled", "completed", "expired") and assignment["state"] == "active")
            require(snapshot == {"generation": assignment["generation"], "state": phase})
            require((phase == "expired") == (now >= assignment["deadline"]))
            assignment["state"] = phase

    seq = db.execute("SELECT seq FROM sqlite_sequence WHERE name='events'").fetchall()
    require([r[0] for r in seq] == ([revision] if revision else []))
    for table in ("assignments", "retries"):
        require(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == len(facts))
    for row in db.execute("""SELECT a.*, r.key_hash FROM assignments a
                             JOIN retries r USING (owner, reference)"""):
        require(facts.pop(row["reference"]) == dict(row))
    require(not facts)
