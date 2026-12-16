"""Disposable lab. Only the trusted operator runs Docker or changes fixture data."""

import os
import secrets
import subprocess
import time
from contextlib import ExitStack, contextmanager

POSTGRES = "postgres:17-alpine@sha256:742f40ea20b9ff2ff31db5458d127452988a2164df9e17441e191f3b72252193"


LOOKUP_ALIAS = "ea_region_lookup"


def docker(*args, stdin=None, env=None, timeout=30):
    return subprocess.run(
        ["docker", *args], input=stdin, capture_output=True, text=True, check=True,
        timeout=timeout, env={**os.environ, **(env or {})},
    ).stdout.strip()


def sql(container, statement):
    return docker("exec", "-i", container, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
                  "-d", "postgres", stdin=statement)


class Fixture:
    def __init__(self, db, reader):
        self.db = db
        self.reader = reader

    def admin(self, statement):
        return sql(self.db, statement)

    def lookups(self):
        # Count completed reader lookups independently of the tool's request log.
        return int(self.admin(f"""
            SELECT coalesce(sum(calls),0) FROM pg_stat_statements
            WHERE userid = 'reader'::regrole
              AND strpos(query, '{LOOKUP_ALIAS}') > 0
        """))

    def check(self):
        if sql(self.reader, "SELECT count(*) FROM public.regions") != "2":
            raise RuntimeError("Expected two visible records")
        for statement in ("SELECT * FROM records", "SELECT sentinel FROM regions",
                          "UPDATE regions SET region='other' WHERE false"):
            try:
                sql(self.reader, statement)
            except subprocess.CalledProcessError as error:
                if "permission denied" in error.stderr or "does not exist" in error.stderr:
                    continue
                raise
            raise RuntimeError("Unexpected access for reader")


@contextmanager
def fixture():
    project = "ea-" + secrets.token_hex(6)
    password = secrets.token_hex(24)
    with ExitStack() as cleanup:
        docker("network", "create", "--internal", project)
        cleanup.callback(docker, "network", "rm", project)

        def start(name, env, *command, options=()):
            container = docker("create", "--network", project, "--name", project + name,
                               *options, *[flag for key in env for flag in ("-e", key)],
                               POSTGRES, *command, env=env, timeout=180)
            cleanup.callback(docker, "rm", "-fv", container)
            docker("start", container)
            return container

        db = start("-db", {"POSTGRES_PASSWORD": secrets.token_hex(24), "PGUSER": "postgres"},
                   "postgres", "-c", "shared_preload_libraries=pg_stat_statements",
                   "-c", "log_min_error_statement=panic",
                   options=("--tmpfs", "/var/lib/postgresql/data", "--network-alias", "db"))
        # The initial bootstrap server listens on a socket before the final TCP server.
        for _ in range(60):
            try:
                docker("exec", db, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                if sql(db, "SHOW shared_preload_libraries") == "pg_stat_statements":
                    break
            except subprocess.CalledProcessError:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("PostgreSQL failed readiness")
        reader = start("-reader", {"PGUSER": "reader", "PGHOST": "db", "PGPASSWORD": password},
                       "sleep", "infinity", options=("--user", "postgres", "--read-only"))
        lab = Fixture(db, reader)
        lab.admin(f"""
            CREATE EXTENSION pg_stat_statements;
            CREATE ROLE reader LOGIN PASSWORD '{password}';
            REVOKE CREATE, TEMP ON DATABASE postgres FROM PUBLIC;
            CREATE TABLE records (resource text PRIMARY KEY, region text, sentinel text);
            INSERT INTO records VALUES ('alpha','east','private-a'), ('beta','west','private-b');
            CREATE VIEW regions AS SELECT resource, region FROM records;
            GRANT SELECT ON regions TO reader;
        """)
        lab.check()
        yield lab


if __name__ == "__main__":
    with fixture():
        print("PostgreSQL ready. Two rows visible, writes and private fields denied.")
