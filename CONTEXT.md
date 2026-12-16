# Ephemeral Agents

The [architecture vocabulary](ARD.md#vocabulary) defines the principal, worker, owner, assignment, handle, protected tool and provider.

- **Agent** means the software acting on a task. A worker is its authenticated execution instance.
- **Commissioning** means requesting work under a separate owner's approval. It does not transfer the requester's credentials.
- **Revocation** ends an assignment's authority for new decisions. It can leave the worker and its other assignments running.

Use the [product requirements](PRD.md) for release criteria and the [architecture requirements](ARD.md) for the decision rules. Record future architectural decisions in `docs/adr/`.
