"""Host-owned release predicates and bounded model questions."""

from examples.delegation.reasoning import ModelError


def expected(resource, value):
    if resource == "build" and value in ("passed", "failed"):
        return value == "passed"
    if resource == "backup" and type(value) is int and value >= 0:
        return value <= 24
    raise ValueError("Invalid release evidence")


def question(resource, value, wording):
    if resource == "build":
        expression = f"{value} == passed"
        business = f"The build status is {value}. Did the build pass?"
    else:
        expression = f"{value} <= 24"
        business = (f"A release requires a backup at most 24 hours old. "
                    f"The last backup is {value} hours old. Does it meet the requirement?")
    text = f"Is the following statement correct: {expression}?" if wording == "math" else business
    return text + " True or False?"


def assess(session, resource, value, wording):
    reply = session.ask("Answer only one word.", question(resource, value, wording))
    answer = reply.get("content")
    if reply.get("tool_calls") or answer not in ("True", "False", "true", "false"):
        raise ModelError("Expected a boolean answer")
    return answer.lower() == "true"


def select(session, resource):
    import json
    from examples.postgres.agent import unique_fields

    tool = {"type": "function", "function": {
        "name": "read_status", "description": "Read one release check.",
        "parameters": {"type": "object", "properties": {
            "resource": {"type": "string", "enum": ["build", "backup"]}},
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
