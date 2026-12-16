"""Networkless specialist. Ask for one tool selection, then assess its result."""

import json


def send(value):
    print(json.dumps(value), flush=True)


def infer(request):
    send(request)
    return json.loads(input())


if __name__ == "__main__":
    while True:
        try:
            message = json.loads(input())
        except EOFError:
            break
        if message == "ready":
            send("ready")
        elif "resource" in message:
            send(infer({"select": message["resource"]}))
        else:
            send({"matches_east": infer({"compare": message["region"]})})
