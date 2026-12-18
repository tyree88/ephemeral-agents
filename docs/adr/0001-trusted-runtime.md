# ADR 0001 · An application-managed authorization runtime

Accepted for design on 2026-12-18 by the maintainer. [Rust M4](../../BUILD_PLAN.md#m4--decide-whether-to-expand-the-transfer) evaluates the transfer. [#125](https://github.com/tyree88/ephemeral-agents/issues/125) still requires a separate decision before implementation of M5.

## Decision

The organization governs authority. A trusted supervisor manages one independent local runtime for its application (B1). An agent chooses how to pursue its objective within that authority. The primary goal is one enforcement implementation. Language independence is a requirement and operational cost is a constraint.

Today the Python host enforces protected reads. It can use the [stateless Rust evaluator](../../rust/README.md) for invocation and release. The independent Rust host below is the destination. The evaluator alone cannot detect stale facts.

## Trust and control

- **Organization and owner.** Establish trusted policy, permitted principals, resource scope, maximum duration and any delegated approval rights. A configuration value or a request from an application grants nothing. Replacing an assignment requires an authorized decision.
- **Application supervisor.** Start the approved runtime, establish its identity, supervise workers and stop them. Keep owner commands on an authenticated private control channel. Only an independently authorized principal can approve or withdraw work. A supervisor may exercise only the rights delegated to it.
- **Trusted runtime.** Bind a verified execution to a fresh alias and one assignment per request. Resolve live state, scope, intended recipient and trusted time. Order transitions, decisions and audit with cancellation. Reject at the deadline. Keep the decision library stateless and put state and effects in the host.
- **Trusted adapters.** Establish execution proof and mediate the exact provider action under runtime control. Keep credentials and alternate provider routes away from workers. Domain adapters can verify facts. The runtime controls what leaves the trusted boundary.
- **Workers and SDKs.** Expose protected execution only. A handle identifies an assignment and cannot prove identity. Never accept an SDK's cached decision, claimed worker identity or request to skip a check.

## A read across the boundary

1. The owner authorizes a time-bounded metadata read. The worker invokes the protected tool. Verify the channel and current authority immediately before admitting the exact request. A refusal means zero provider calls.
2. Perform provider I/O outside the authority lock. Keep the response inside the trusted host. Verify the recipient, identity, scope, time and current authority again before releasing only permitted fields. Cancellation committed before this decision withholds the result even after one provider call. A release already authorized can finish.
3. Independently authorize publication of a finding to its intended audience. Correlate decision records, provider attempts, worker receipt and publication separately. None of these observations alone proves the next.

## Failure and recovery

Local decisions can operate without the internet when all required authoritative sources are present. If required verification is unavailable, deny the affected operation, including a pending release. Never fall back to a cached allow, an alternate engine or newly activated offline permissions. An outage alone does not revoke an assignment. Recheck current state on recovery. Preserve the original deadline and any intervening cancellation.

Acknowledge cancellation only after confirmation. Ordinary cancellation leaves independent assignments usable. If the host cannot establish safe state after a failed write, block work within the affected trust boundary. The [single-host SQLite fixture](../sqlite-recovery.md) fences the host. A restart invalidates every previous live binding and handle. Verify history and resolve disputes independently before serving. Require a fresh execution binding, owner approval and request key. A receipt cannot issue authority or deliver an old result.

## Alternatives and limits

An embedded library in a trusted application host can enforce the contract with fewer process boundaries. A separate host makes worker privileges and a shared SDK contract easier to test across languages, at the cost of process supervision, authentication, packaging and transport. The local model trusts the supervisor, runtime distribution, clock and host. It does not contain a privileged host administrator. Process separation alone cannot prevent direct access through independent credentials.

Keep the execution semantics usable by a future organization-managed host shared by applications (B2). Defer remote transport, distributed ordering, bounded offline delegation and additional agent capabilities. Recheck the [comparison plan](../rust-m4-comparison.md) at M6 for the actual process boundary, require a second language at M8 and verify SQLite separately under #139. A default switch still requires #143.

The [architecture proposal](https://github.com/tyree88/ephemeral-agents/pull/105) informs the design, especially instance identity, fresh decisions, independent publication, trusted time and revocation. The [current contract](../../ARD.md) describes what has been demonstrated.
