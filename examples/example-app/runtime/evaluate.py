"""Direct synthetic inference probe. No workers or provider access."""

import json
from collections import Counter
from contextlib import ExitStack

import live
import release

CASES = {"build": ("passed", "failed"), "backup": (23, 24, 25, 32, 48)}


def evaluate(port):
    for resource, values in CASES.items():
        for value in values:
            expected = release.expected(resource, value)
            for wording in ("math", "business"):
                status = "unavailable"
                if port:
                    try:
                        answer = release.assess(live.Session(port), resource, value, wording)
                        status = "correct" if answer == expected else "contradictory"
                    except live.ModelError as error:
                        status = "invalid" if str(error) == "Expected a boolean answer" else "unavailable"
                yield dict(resource=resource, value=value, expected=expected, wording=wording, status=status)


if __name__ == "__main__":
    with ExitStack() as cleanup:
        port, error = live.start_model(cleanup)
        rows = list(evaluate(port))
        counts = Counter(correct=0, contradictory=0, invalid=0, unavailable=0)
        counts.update(row["status"] for row in rows)
        print(json.dumps(dict(pinned_sha256=live.WEIGHTS, startup_error=error, temperature=0,
                              reasoning=False, max_tokens=128, attempts=len(rows), counts=counts, rows=rows)))
        if error or counts["unavailable"]:
            raise SystemExit(1)
