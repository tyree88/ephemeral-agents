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


def _approval(s, ref, now):
    require(s["reference"] == ref and re.fullmatch("[a-f0-9]{24}", ref))
    require(re.fullmatch("[a-f0-9]{32}", s["generation"]))
    require(re.fullmatch("[a-f0-9]{64}", s["key_hash"]))
    require(s["state"] == "active" and s["worker"] == s["recipient"])
    Request(s["worker"], s["action"], s["resource"], s["recipient"], s["duration"], "check")
    require(type(s["owner"]) is str and s["owner"])
    require(math.isfinite(s["deadline"]) and s["deadline"] == now + s["duration"] > now)


def _decision(s, a, phase, now, pending, seen):
    require(s["kind"] == "authorization" and s["phase"] == phase and s["time"] == now)
    require(s["assignment"] == a["reference"] and s["worker"] == a["worker"])
    require(s["operation"] == a["action"] and s["approved_resource"] == a["resource"])
    key = s["request_id"]
    require(re.fullmatch("[a-f0-9]{24}", key))
    allowed = s["reason"] == "approved"
    require(s["decision"] == ("allow" if allowed else "deny"))
    if allowed:
        require(a["state"] == "active" and now < a["deadline"])
        require(s["principal"] == a["worker"] and s["requested_resource"] == a["resource"])
    else:
        require(s["reason"] in ("wrong_worker", "wrong_recipient", "outside_assignment",
                                "authority_unavailable", "invalid_time", "invalid_assignment",
                                "unknown_assignment", "expired", "completed", "cancelled"))
        if s["reason"] in ("expired", "completed", "cancelled"):
            require(s["reason"] == a["state"])
    if phase == "invoke":
        require(key not in seen)
        seen.add(key)
        if allowed:
            pending[key] = a["reference"]
    else:
        require(pending.pop(key, None) == a["reference"])


def replay(db):
    facts, pending, seen = {}, {}, set()
    revision = 0
    for e in db.execute("SELECT * FROM events ORDER BY revision"):
        revision += 1
        require(e["revision"] == revision and e["version"] == 1)
        require(re.fullmatch("[a-f0-9]{32}", e["event_id"]))
        ref, phase, now = e["reference"], e["phase"], e["recorded_at"]
        require(math.isfinite(now))
        s = json.loads(e["snapshot"], object_pairs_hook=_unique)
        if phase == "approve":
            require(ref not in facts)
            _approval(s, ref, now)
            facts[ref] = s
            continue
        a = facts[ref]
        require(s["generation"] == a["generation"])
        if phase in ("invoke", "release"):
            _decision(s, a, phase, now, pending, seen)
        else:
            require(phase in ("cancelled", "completed", "expired") and a["state"] == "active")
            require(s == {"generation": a["generation"], "state": phase})
            require((phase == "expired") == (now >= a["deadline"]))
            a["state"] = phase

    seq = db.execute("SELECT seq FROM sqlite_sequence WHERE name='events'").fetchall()
    require([r[0] for r in seq] == ([revision] if revision else []))
    for table in ("assignments", "retries"):
        require(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == len(facts))
    for row in db.execute("""SELECT a.*, r.key_hash FROM assignments a
                             JOIN retries r USING (owner, reference)"""):
        require(facts.pop(row["reference"]) == dict(row))
    require(not facts)
