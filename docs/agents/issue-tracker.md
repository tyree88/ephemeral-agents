# GitHub Issues

Track specs and tasks in [tyree88/ephemeral-agents](https://github.com/tyree88/ephemeral-agents/issues). Use the GitHub CLI from this checkout. Confirm the remote with `git remote -v`.

- Find tickets with `gh issue list --state all --limit 200`. Search for the build-plan ID before creating anything.
- Read a ticket with `gh issue view NUMBER --comments`. Use `gh issue view NUMBER --json labels,body,state` for structured data.
- Publish specs and tasks with `gh issue create --title TITLE --body-file FILE`. Link each task to the parent spec, preserve its plan ID and include its acceptance check.
- Track blockers with native GitHub dependencies. If unavailable, use a `Blocked by: #NUMBER` line. A triage label alone does not clear blockers.
- Update with `gh issue edit NUMBER --add-label LABEL` or `--remove-label LABEL`. Record verification with `gh issue comment NUMBER --body TEXT` and close completed work with `gh issue close NUMBER`.
- GitHub Issues owns live status. The build plan defines scope and order. Use synthetic data and redact credentials from all public evidence.

**PRs as a request surface: no.**
