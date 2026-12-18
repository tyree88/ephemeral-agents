"""Run the complete M4 experiment, writing one summary per fresh process."""
import json
import os
from pathlib import Path
import subprocess
import sys

from workload import require

ROOT = Path(__file__).resolve().parents[2]
LOADS = (1, 10, 100)
PAIRS = range(1, 6)


def jobs():
    for lanes in LOADS:
        for pair in PAIRS:
            order = ("python", "rust") if pair % 2 else ("rust", "python")
            for mode in ("decision", "protected", "cancellation"):
                for engine in order:
                    yield lanes, pair, mode, engine
                if mode == "decision":
                    yield lanes, pair, mode, "native"


def trial(lanes, pair, mode, engine):
    require((lanes, pair, mode, engine) in jobs(), "invalid trial")
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    if mode == "decision":
        import decisions
        target = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "rust/target"))
        result = decisions.measure(engine, lanes, target / "release/examples/decisions")
    else:
        import protected
        result = protected.measure(engine, lanes, mode == "cancellation")
    return dict(result, lanes=lanes, pair=pair, mode=mode, engine=engine)


def main():
    if len(sys.argv) == 1:
        for job in jobs():
            print(*job, file=sys.stderr, flush=True)
            subprocess.run([sys.executable, "-B", __file__, *map(str, job)], check=True)
    else:
        _, lanes, pair, mode, engine = sys.argv
        print(json.dumps(trial(int(lanes), int(pair), mode, engine), separators=(",", ":")))


if __name__ == "__main__":
    main()
