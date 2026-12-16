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


while True:
    command = json.loads(input())
    if isinstance(command, dict) and "probe" in command:
        send(isolated(command["probe"]))
    else:
        send(command)
