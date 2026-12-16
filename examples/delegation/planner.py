"""List-only discovery. The model votes on each alias and cannot supply authority."""

from .review import discover


def propose(inventory, session):
    # Validate the entire inventory before sending even one item to the model.
    if type(inventory) is not list or len(inventory) > 2:
        raise ValueError("Unexpected inventory size")
    seen = set()
    for item in inventory:
        if (type(item) is not dict or set(item) != {"resource", "classification", "environment", "status"}
                or item["resource"] not in ("alpha", "beta") or item["resource"] in seen
                or item["classification"] not in ("confidential", "restricted")
                or item["environment"] != "production" or item["status"] not in ("unknown", "verified")):
            raise ValueError("Invalid inventory")
        seen.add(item["resource"])

    requests = []
    for row in inventory:
        context = ("Resource {resource}. Classification {classification}. "
                   "Environment {environment}. ").format(**row)
        if session.compare(row["status"], "unknown", context):
            requests.append({"resource": row["resource"]})
    return discover(requests)
