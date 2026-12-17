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
