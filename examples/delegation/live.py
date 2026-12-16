"""Opt-in local model evaluation using synthetic data."""

import os
from pathlib import Path

from examples.postgres.fixture import fixture
from examples.postgres.inference import model
from examples.postgres.provider import Postgres
from .reasoning import ModelWorker, Session
from .review import Commissioner, discover


def main():
    path = Path(os.getenv("MODEL_PATH", ".scratch/qwen.gguf"))
    if not path.is_file():
        raise SystemExit("Missing local model. See examples/postgres/README.md")
    with model(str(path)) as port, fixture() as lab:
        session = Session(port)
        proposal, = discover([{"resource": "alpha"}])
        review = Commissioner().decide("owner", "one", proposal, allow=True)
        provider = Postgres(lab.reader)
        with review.start("owner", provider, lambda _: ModelWorker(session)) as run:
            finding = run.deliver("reviewer")
        print(f"alpha | inference calls {session.calls} | reads {lab.lookups()} | {finding}")


if __name__ == "__main__":
    main()
