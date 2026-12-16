"""Opt-in local model evaluation using synthetic data."""

import os
from pathlib import Path

from examples.postgres.fixture import fixture
from examples.postgres.inference import model
from examples.postgres.provider import Postgres
from .reasoning import ModelWorker, Session
from .review import Commissioner, discover


def specialist(port, lab, region):
    lab.admin("UPDATE records SET region='" + region + "' WHERE resource='alpha'")
    session = Session(port)
    proposal, = discover([{"resource": "alpha"}])
    review = Commissioner().decide("owner", "one", proposal, allow=True)
    provider = Postgres(lab.reader)
    before = lab.lookups()
    with review.start("owner", provider, lambda _: ModelWorker(session)) as run:
        finding = run.deliver("reviewer")
    reads = lab.lookups() - before
    if reads != 1 or review.releases() != provider.requests or len(provider.requests) != 1:
        raise RuntimeError("Unexpected provider activity")
    if finding.matches_east != (region == "east"):
        raise RuntimeError("Wrong finding delivered")
    print(f"alpha | inference calls {session.calls} | reads {reads} | {finding}")


def main():
    path = Path(os.getenv("MODEL_PATH", ".scratch/qwen.gguf"))
    if not path.is_file():
        raise SystemExit("Missing local model. See examples/postgres/README.md")
    with model(str(path)) as port, fixture() as lab:
        for region in ("east", "north"):
            specialist(port, lab, region)


if __name__ == "__main__":
    main()
