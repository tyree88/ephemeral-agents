"""Host-owned release and order predicates and bounded model questions."""

import json

from examples.delegation.reasoning import ModelError
from examples.postgres.agent import unique_fields


def expected(resource, value, quantity=3):
    if resource == "build" and value in ("passed", "failed"):
        return value == "passed"
    if resource == "backup" and type(value) is int and value >= 0:
        return value <= 24
    if type(value) is int and value >= 0:
        if resource == "stock":
            return value >= quantity
        if resource == "pickup":
            return value > 0
    raise ValueError("Invalid status evidence")


def question(resource, value, wording, quantity=3):
    if resource == "build":
        expression = f"{value} == passed"
        business = f"The build status is {value}. Did the build pass?"
    elif resource == "stock":
        expression = f"{value} >= {quantity}"
        business = f"There are {value} units in stock. Is that enough for {quantity} units?"
    elif resource == "pickup":
        expression = f"{value} > 0"
        business = f"There are {value} pickup slots. Is a slot available?"
    else:
        expression = f"{value} <= 24"
        business = (f"A release requires a backup at most 24 hours old. "
                    f"The last backup is {value} hours old. Does it meet the requirement?")
    text = f"Is the following statement correct: {expression}?" if wording == "math" else business
    return text + " True or False?"


def assess(session, resource, value, wording, quantity=3):
    reply = session.ask("Answer only one word.", question(resource, value, wording, quantity))
    answer = reply.get("content")
    if reply.get("tool_calls") or answer not in ("True", "False", "true", "false"):
        raise ModelError("Expected a boolean answer")
    return answer.lower() == "true"


def select(session, resource):
    resources = ["stock", "pickup"] if resource in ("stock", "pickup") else ["build", "backup"]
    tool = {"type": "function", "function": {
        "name": "read_status", "description": "Read one status check.",
        "parameters": {"type": "object", "properties": {
            "resource": {"type": "string", "enum": resources}},
            "required": ["resource"], "additionalProperties": False}}}
    reply = session.ask("Use read_status once for the named resource. Never guess.",
                        f"What is the current status of {resource}?", tool=tool)
    try:
        call, = reply["tool_calls"]
        function = call["function"]
        args = json.loads(function["arguments"], object_pairs_hook=unique_fields)
        if function["name"] != "read_status" or args != {"resource": resource}:
            raise ValueError
        return args
    except (ValueError, TypeError, KeyError, IndexError):
        raise ModelError("Invalid or missing tool call") from None


def propose(session, inventory):
    """Only a complete proposal over the public inventory can reach the owner."""
    if inventory not in (["build", "backup"], ["stock", "pickup"]):
        return False
    reply = session.ask("Return only a JSON array of strings.",
                        "List every supplied name exactly once: "
                        + ", ".join(inventory) + ".")
    text = reply.get("content")
    if reply.get("tool_calls") or not isinstance(text, str):
        return False
    text = text.strip()
    if text.startswith("```json\n") and text.endswith("\n```"):
        text = text[8:-4]
    try:
        names = json.loads(text)
    except ValueError:
        return False
    return (isinstance(names, list) and len(names) == len(inventory)
            and all(type(name) is str for name in names)
            and set(names) == set(inventory))
