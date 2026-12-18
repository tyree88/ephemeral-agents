"""Opt-in local inference. Prompts and model paths stay on the host."""

import hashlib
import json
import os
import release
from pathlib import Path

from examples.delegation.planner import propose
from examples.delegation.reasoning import ModelError, Session
from examples.postgres.inference import model

WEIGHTS = "ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a"


def start_model(cleanup):
    path = Path(os.getenv("EA_MODEL", Path(__file__).resolve().parents[3] / ".scratch/qwen.gguf"))
    try:
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != WEIGHTS:
                return None, "invalid_weights"
    except OSError:
        return None, "missing_weights"
    try:
        return cleanup.enter_context(model(str(path))), None
    except (OSError, RuntimeError):
        return None, "model_unavailable"


def start(cleanup):
    port, error = start_model(cleanup)
    if error:
        return None, error
    try:
        proposals = propose([dict(resource="alpha", classification="confidential",
                                  environment="production", status="unknown")], Session(port))
        if len(proposals) != 1 or proposals[0].resource != "alpha":
            return None, "no_proposal"
        return port, None
    except (OSError, RuntimeError):
        return None, "model_unavailable"
    except ModelError as error:
        return None, reason(error)


def reason(error):
    if isinstance(error.__cause__, TimeoutError) or "Late" in str(error):
        return "timeout"
    if "missing tool call" in str(error):
        return "invalid_selection"
    return "invalid_reply"


def assess(session, channel, receive, region):
    if receive(channel) != {"compare": region}:
        raise ValueError("Unexpected assessment request")
    try:
        claim = session.compare(region, "east")
        if claim != (region == "east"):
            raise ModelError("Unsupported assessment")
        channel.sendall(json.dumps({"matchesEast": claim}).encode() + b"\n")
    except ModelError as error:
        channel.sendall(b'{"inconclusive":true}\n')
        return reason(error)


def assess_release(session, channel, receive, resource, value, expected, quantity):
    if receive(channel) != {"compare": value}:
        raise ValueError("Unexpected assessment request")
    try:
        claim = release.assess(session, resource, value, "math", quantity)
        if claim is expected:
            channel.sendall(json.dumps({"finding": claim}).encode() + b"\n")
            return None
        failure = "contradiction"
    except ModelError as error:
        failure = reason(error)
    channel.sendall(b'{"inconclusive":true}\n')
    return failure
