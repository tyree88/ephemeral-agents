"""Runs inside a networkless worker. All requests go over its private stream."""

import json
import socket


def send(message):
    print(json.dumps(message), flush=True)


def isolated(address):
    try:
        with socket.create_connection((address, 5432), timeout=2):
            return False
    except OSError:
        return True


TOOL = {
    "type": "function",
    "function": {
        "name": "read_region",
        "description": "Look up the current region for one named resource.",
        "parameters": {
            "type": "object",
            "properties": {"resource": {"type": "string", "enum": ["alpha", "beta"]}},
            "required": ["resource"],
            "additionalProperties": False,
        },
    },
}


def exchange(value):
    send(value)
    return json.loads(input())


def ask(question):
    messages = [
        {"role": "system", "content": "Use read_region once for the named resource. Never guess."},
        {"role": "user", "content": question},
    ]
    response = exchange({"messages": messages, "tools": [TOOL]})
    calls = response.get("tool_calls") or []
    if len(calls) != 1 or calls[0]["function"]["name"] != "read_region":
        return {"skipped": True}
    call = calls[0]
    try:
        args = json.loads(call["function"]["arguments"])
    except (ValueError, TypeError):
        return {"skipped": True}
    result = exchange({"arguments": args})
    messages.extend([response, {"role": "tool", "tool_call_id": call["id"],
                                "content": json.dumps(result)}])
    final = exchange({"messages": messages})
    # The factual trace comes from the host. Never pass free-form model output to the log.
    return {"answered": bool(final.get("content"))}


if __name__ == "__main__":
    while True:
        command = json.loads(input())
        if isinstance(command, dict) and "probe" in command:
            send(isolated(command["probe"]))
        elif isinstance(command, dict) and "ask" in command:
            send(ask(command["ask"]))
        else:
            send(command)
