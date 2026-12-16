"""Local commissioning example. Only the trusted host calls this module."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Proposal:
    resource: str
    requester: str = "discovery"
    recipient: str = "reviewer"
    action: str = "metadata.read"
    specialist: str = "region-check"


def discover(inventory):
    """The list-only agent sees aliases. The host supplies every other field."""
    proposals = []
    for item in inventory:
        if (type(item) is not dict or set(item) != {"resource"}
                or item["resource"] not in ("alpha", "beta")):
            raise ValueError("Unknown inventory entry")
        proposals.append(Proposal(item["resource"]))
    return proposals
