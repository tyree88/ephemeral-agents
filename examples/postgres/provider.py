"""The tool gets the reader container ID. Operator credentials stay in the fixture."""

import re
import subprocess

from examples.postgres.fixture import LOOKUP_ALIAS, sql


class Unavailable(Exception):
    pass


class Postgres:
    def __init__(self, reader):
        self.reader = reader
        self.requests = []

    def __call__(self, resource, request_id):
        # psql parses backslash commands before binding. Only accept canonical identifiers.
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", resource):
            raise ValueError("Invalid resource")
        self.requests.append(request_id)
        try:
            region = sql(self.reader, f"""SELECT region FROM public.regions AS {LOOKUP_ALIAS} WHERE resource = $1
                \\bind '{resource}'
                \\g
            """)
        except subprocess.SubprocessError:
            raise Unavailable("Lookup unavailable") from None
        if not region:
            raise Unavailable("Lookup unavailable")
        return {"region": region}
