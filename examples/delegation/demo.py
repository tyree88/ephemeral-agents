"""Deterministic, offline walkthrough. Run from the repo root with python3 -m."""

from .review import Commissioner, discover


def main():
    host = Commissioner()
    calls = []
    rows = {"alpha": "east", "beta": "west"}

    def lookup(resource, request_id):
        calls.append(request_id)
        return {"region": rows[resource]}

    alpha, beta = discover([{"resource": alias} for alias in rows])
    print("Discovery proposed alpha and beta")
    if host.decide("owner", "blocked", beta, allow=False) is not None:
        raise RuntimeError("Unexpected approval")
    print("Owner denied beta")
    first, peer = [host.decide("owner", key, alpha, allow=True) for key in ("a", "b")]
    print("Owner approved two alpha reviews")
    with first.start("owner", lookup) as a, peer.start("owner", lookup) as b:
        print("Two workers running")
        first.cancel("owner")
        try:
            a.deliver("reviewer")
        except PermissionError:
            if calls or first.authority.events[-1]["reason"] != "cancelled":
                raise
            print("A cancelled | reads 0 | no finding")
        else:
            raise RuntimeError("Late delivery")
        finding = b.deliver("reviewer")
        release = peer.authority.events[-2]
        if release["phase"] != "release" or calls != [release["request_id"]]:
            raise RuntimeError("Unexpected provider activity")
        print(f"B completed | reads {len(calls)} | matches_east {finding.matches_east}")
    if any(run.worker.process.poll() is None for run in (a, b)):
        raise RuntimeError("Worker still running")
    print("Both workers retired")


if __name__ == "__main__":
    main()
