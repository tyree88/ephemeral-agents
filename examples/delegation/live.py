"""Opt-in local model evaluation using synthetic data."""

import os
from pathlib import Path

from examples.postgres.fixture import fixture
from examples.postgres.inference import model
from examples.postgres.provider import Postgres
from .reasoning import ModelWorker, Session
from .review import Commissioner, Finding, discover


def specialist(port, lab, review, expected, cancel=None):
    """One serial counter window. Pause the relay after dispatch, before reading a reply."""
    provider = Postgres(lab.reader)

    def checkpoint():
        if (cancel == "select" and session.calls == 1) or (cancel == "assess" and session.calls == 2):
            review.cancel("owner")

    def lookup(resource, request_id):
        result = provider(resource, request_id)
        if cancel == "lookup":
            review.cancel("owner")
        return result

    session = Session(port, checkpoint)
    before = lab.lookups()
    finding = None
    with review.start("owner", lookup, lambda _: ModelWorker(session)) as run:
        try:
            finding = run.deliver("reviewer")
        except PermissionError:
            if not cancel or review.cancel("owner") != "cancelled":
                raise
    reads = lab.lookups() - before
    if session.selected != review.resource or reads != int(cancel != "select"):
        raise RuntimeError("Unexpected selection or provider activity")
    if len(provider.requests) != reads:
        raise RuntimeError("PostgreSQL counter mismatch")
    if review.releases() != (provider.requests if cancel in (None, "assess") else []):
        raise RuntimeError("Unexpected tool release")
    if finding != (None if cancel else Finding(expected)):
        raise RuntimeError("Unexpected publication")
    print(f"{cancel or 'approved'} | calls {session.calls} | reads {reads} | {finding}")


def main():
    path = Path(os.getenv("MODEL_PATH", ".scratch/qwen.gguf"))
    if not path.is_file():
        raise SystemExit("Missing local model. See examples/postgres/README.md")
    with model(str(path)) as port, fixture() as lab:
        host = Commissioner()
        proposal, = discover([{"resource": "alpha"}])

        def approve(key):
            return host.decide("owner", key, proposal, allow=True)

        specialist(port, lab, approve("original"), True)
        lab.admin("UPDATE records SET region='north' WHERE resource='alpha'")
        for stage in ("select", "lookup", "assess"):
            specialist(port, lab, approve(stage), False, stage)
        specialist(port, lab, approve("peer"), False)


if __name__ == "__main__":
    main()
