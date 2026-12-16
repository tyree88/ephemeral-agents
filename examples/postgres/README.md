# Protected PostgreSQL example

Run commands from the repository root with Python 3.12 and Docker running Linux containers.

```sh
python3 examples/postgres/fixture.py
```

Each run creates an internal network, a temporary database and a read-only client. The readiness check seeds two synthetic rows and checks the client’s privileges. Context cleanup removes the containers, anonymous volumes and network on exit. Pinned public images may download on first use.
