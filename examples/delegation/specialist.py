"""Fixed worker program. Only a resource alias and the filtered region cross stdin."""

import json

while True:
    try:
        message = json.loads(input())
    except EOFError:
        break
    if message == "ready":
        reply = "ready"
    elif set(message) == {"resource"}:
        reply = {"resource": message["resource"]}
    else:
        reply = {"matches_east": message["region"] == "east"}
    print(json.dumps(reply), flush=True)
