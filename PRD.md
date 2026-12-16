# Product requirements · Ephemeral Agents

**Release target: local reference implementation.** Design only. The primary user is a developer adding revocable access to an existing agent tool. The operator who approves work needs to stop one assignment without taking another offline.

## The outcome

A developer can keep their agent, identity provider and orchestration framework. They connect a protected tool to an authorization decision, approve one action on one resource, and demonstrate exactly when that permission ends. An operator can trace the decision to an agent and assignment without collecting prompts, credentials or resource contents.

**First use case.** A and B both review metadata for bucket alpha. A's assessment is cancelled. Both agents stay online with valid sessions. A loses access while B continues. The provider sees only B's post-cancellation read.

## Release criteria

All rows are required for the local release. Each links the user outcome to black-box checks in the [implementation spec](SPEC.md#testing-decisions) and work in the [build plan](BUILD_PLAN.md).

| ID | Developer or operator outcome | Checks | Work |
|---|---|---|---|
| RQ1 | An owner approves a bounded assignment. Duplicate delivery cannot expand it. | T1 | A1–A5 |
| RQ2 | The tool distinguishes authenticated workers and rejects exchanged handles, wrong operations and other resources. | T2, T3 | A6, A9 |
| RQ3 | Revocation, expiry and completion stop the next call. Another valid assignment keeps working. | T4, T5 | A7, A10 |
| RQ4 | Missing authority denies access. Previously admitted work cannot publish after revocation if release is checked afterward. | T6, T7 | A7, A11 |
| RQ5 | A reviewer can reconstruct decisions and count provider calls without seeing secrets. | T8 | A8, A11 |
| RQ6 | A new contributor can reproduce the comparison offline using one command after setup. | T9 | A12, P1–P3 |

## Boundaries

The core owns assignment decisions. The integrating application owns authentication infrastructure, worker lifecycle, resource credentials and the protected access path. The local example supplies a trusted launcher and synthetic provider so the boundary is visible. Existing agents may remain running across tasks.

The first release makes no claim of universal compatibility. Claim portability only for runtime pairs that pass the same checks. The A2A specialist example, cloud deployment and independent OAuth issuer experiment each have their own opt-in milestone. None changes the local release criteria.

## How to judge a proposed change

Ask which requirement it satisfies and what a caller could observe if it were missing. Keep framework, protocol and cloud decisions outside the core. Record the evidence for a completed task in its change review. If an experiment needs live credentials, external services or spend, keep it out of the offline suite.

## Document ownership

- This document defines who benefits and what qualifies for release.
- The [spec](SPEC.md) defines user stories and observable behavior.
- The [architecture requirements](ARD.md) define trust assumptions, decision order and failure handling.
- The [build plan](BUILD_PLAN.md) tracks dependencies and delivery. [GitHub Issues](https://github.com/tyree88/ephemeral-agents/issues/1) tracks live implementation status.
