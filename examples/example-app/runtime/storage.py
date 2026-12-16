"""One disposable database. Attribute each statement with a run-local NOLOGIN role."""

import re

from examples.postgres.fixture import LOOKUP_ALIAS, docker, sql


class MeasuredStorage:
    def __init__(self, lab):
        self.lab = lab
        self.expected = set()
        self.address = docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", lab.db)

    def lookup(self, alias, resource, request_id):
        if alias not in ("a", "b", "c") or resource not in ("alpha", "beta") or not re.fullmatch("[0-9a-f]{24}", request_id):
            raise ValueError("Invalid lookup")
        # Only the fixture operator can create the marker. The reader inherits no
        # additional table access. pg_stat_statements groups by executing role.
        role = f"ea_{alias}_{request_id}"
        self.lab.admin(f"""
            CREATE ROLE {role} NOLOGIN;
            GRANT SELECT ON public.regions TO {role};
            GRANT {role} TO reader WITH INHERIT FALSE;
        """)
        region = sql(self.lab.reader, f"""SET ROLE {role};
            SELECT region FROM public.regions AS {LOOKUP_ALIAS} WHERE resource = $1
            \\bind '{resource}'
            \\g
        """)
        if region not in ("east", "west", "north"):
            raise RuntimeError("Expected one region")
        return {"region": region}

    def counts(self):
        rows = self.lab.admin(f"""
            SELECT rolname, sum(calls) FROM pg_stat_statements
            JOIN pg_roles ON userid = oid
            WHERE strpos(query, '{LOOKUP_ALIAS}') > 0 AND rolname <> 'postgres'
            GROUP BY rolname
        """)
        return {name.removeprefix("ea_"): int(count)
                for name, count in (row.split("|") for row in rows.splitlines())}

    def reconcile(self, alias, request_id, admitted):
        marker = f"{alias}_{request_id}"
        if admitted:
            self.expected.add(marker)
        counts = self.counts()
        if counts != dict.fromkeys(self.expected, 1):
            raise RuntimeError("Unattributed, missing or duplicate database read")
        return counts.get(marker, 0)
