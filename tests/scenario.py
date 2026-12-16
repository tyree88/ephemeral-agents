"""Synthetic identities and a provider that deliberately trusts the tool."""

from dataclasses import dataclass, field


@dataclass
class Scenario:
    owner: str = "operator"
    workers: tuple[str, str] = ("worker-a", "worker-b")
    now: int = 0
    calls: list = field(default_factory=list)

    def clock(self):
        return self.now

    def metadata(self, resource, request_id):
        self.calls.append((resource, request_id))
        return {
            "region": {"alpha": "east", "beta": "west"}[resource],
            "private": "synthetic-private-field",
        }
