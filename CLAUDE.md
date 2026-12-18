## Agent skills

### Issue tracker

Track specs and implementation tasks in GitHub Issues. See [issue tracker](docs/agents/issue-tracker.md).

### Triage labels

Use the five default triage labels. See [triage labels](docs/agents/triage-labels.md).

### Domain docs

Use one domain context for the repository. See [domain docs](docs/agents/domain.md).

### Foundational architectural principles

Read the [foundational architectural principles](docs/architecture-principles.md) before design, implementation or review. Identify the relevant P numbers and check the linked behavior against the current code. Preserve implemented guarantees, describe partial coverage precisely and keep proposals outside the current scope unless explicitly adopted. Surface conflicts with the [architecture requirements](ARD.md) before changing behavior. Update the shared principles and regression links when a guarantee or limitation changes.

### Engineering pitfalls

1. Before implementation, review [PITFALLS.md](PITFALLS.md) for the affected code and runtimes. Check whether the proposed change could reintroduce a known failure.
2. During implementation, record new failure modes and update existing rows when a cause, fix or limitation changes. Keep stable IDs and link the issue, PR and regression evidence. Mark missing or manual coverage explicitly.
3. In every PR review, report the relevant PFL IDs, checks run, results and remaining risks. If none apply, say so briefly. Follow the [maintenance guide](PITFALLS.md#checks-and-maintenance).
