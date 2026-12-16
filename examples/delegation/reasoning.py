"""The host owns prompts and budgets. Workers exchange only compact typed values."""

import json
import time
from functools import partial
from pathlib import Path

from examples.postgres.agent import TOOL
from examples.postgres.gateway import IMAGE
from examples.postgres.inference import completion, unique_fields
from workers import DockerWorker

PROGRAM = Path(__file__).with_name("model_worker.py")


class ModelError(Exception):
    """Abstain rather than substituting a host decision for a model output."""


class Session:
    def __init__(self, port, on_sent=None):
        self.deadline = time.monotonic() + 60
        self.port = port
        self.on_sent = on_sent
        self.selected = None
        self.calls = 0
        self.claim = None
        self.tokens = 0
        self.seconds = 0.0

    def ask(self, system, question, *, tool=False):
        payload = {"messages": [{"role": "system", "content": system},
                                {"role": "user", "content": question}]}
        if tool:
            payload["tools"] = [TOOL]
        start = time.monotonic()
        # One tool choice plus one finding, or two list-only discovery votes.
        if self.calls >= 2 or (tool and self.calls) or start >= self.deadline:
            raise ModelError("Inference budget exhausted")
        self.calls += 1
        try:
            phase = "select" if tool else "assess"
            notify = partial(self.on_sent, phase) if self.on_sent else None
            result = completion(self.port, payload, notify)
            if time.monotonic() >= self.deadline:
                raise ModelError("Late model reply")
            usage = result.get("usage", {}).get("total_tokens")
            if usage is None:
                self.tokens = None
            elif self.tokens is not None:
                self.tokens += usage
            message = result["choices"][0]["message"]
            if not isinstance(message, dict):
                raise ModelError("Missing model message")
            return message
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, RuntimeError):
            raise ModelError("Inference unavailable or malformed") from None
        finally:
            self.seconds += time.monotonic() - start

    def select(self, resource):
        reply = self.ask("Use read_region once for the named resource. Never guess.",
                         f"What is the current region of {resource}?", tool=True)
        calls = reply.get("tool_calls") or []
        try:
            if len(calls) != 1 or calls[0]["function"]["name"] != "read_region":
                raise ModelError("Expected one read_region call")
            args = json.loads(calls[0]["function"]["arguments"], object_pairs_hook=unique_fields)
        except (TypeError, KeyError, IndexError, ValueError):
            raise ModelError("Invalid tool call") from None
        if type(args) is not dict or set(args) != {"resource"} or args["resource"] not in ("alpha", "beta"):
            raise ModelError("Invalid arguments")
        self.selected = args["resource"]
        return args

    def compare(self, value, expected, context=""):
        reply = self.ask("Answer only one word.",
                         context + f"Is the following statement correct: {value} == {expected}? True or False?")
        answer = reply.get("content")
        if reply.get("tool_calls") or answer not in ("True", "False", "true", "false"):
            raise ModelError("Expected a boolean answer")
        self.claim = answer.lower() == "true"
        return self.claim

    def relay(self, exchange, value, limit):
        # A failed inference can leave the worker waiting for a reply. Never restart that turn.
        if value != "ready" and "resource" in value and self.calls:
            raise ModelError("Tool selection already attempted")
        request = exchange(value, limit=limit)
        if value == "ready":
            return request
        if "resource" in value and request == {"select": value["resource"]}:
            response = self.select(value["resource"])
        elif "region" in value and request == {"compare": value["region"]}:
            response = self.compare(value["region"], "east")
        else:
            raise PermissionError("Unexpected relay request")
        return exchange(response, limit=limit)


class ModelWorker(DockerWorker):
    def __init__(self, session):
        self.session = session
        super().__init__(IMAGE, ("python", "-I", "-S", "-u", "-c", PROGRAM.read_text()))

    def exchange(self, value, *, limit=128):
        return self.session.relay(super().exchange, value, limit)
