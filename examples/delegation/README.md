# Commission a region review

From the repository root on a Unix host with Python 3.12, run the example and its tests.

```sh
python3 -m examples.delegation.demo
python3 -m unittest discover -s tests -p test_delegation.py -v
```

The planner and specialist are deterministic. This run starts real Python processes, uses synthetic rows and requires no installed packages, credentials, model, network or A2A service.

```text
Discovery proposed alpha and beta
Owner denied beta
Owner approved two alpha reviews
Two workers running
A cancelled | reads 0 | no finding
B completed | reads 1 | matches_east True
Both workers retired
```

## Follow one approval

[Discovery](review.py) receives a list of aliases. The fixture supplies the requester, named reviewer and fixed operation. Only the owner can approve, launch or cancel. Reusing an owner key returns its original decision. Change the scope and the retry fails. Even a failed launch consumes the approval. Use a fresh decision to try again.

The host reserves a fresh alias and starts the clock at approval. Only the bound process can use that assignment. The ready message confirms liveness. The commissioner rejects reuse of a private channel across reviews. The host holds the handle and passes the [specialist](specialist.py) one resource and then a filtered region. The worker computes a boolean. The host limits each reply to 128 bytes before decoding and verifies its shape, the recipient and the live worker before returning the finding. The trusted caller supplies the recipient identity. No remote authentication is demonstrated.

**When does cancellation win?** Before invocation it prevents the read. During the lookup it blocks release to the worker. After the worker sees the region, cancellation can still block the derived finding. Completing the assignment under the authority lock commits local publication. Cancellation after that decision cannot recall a result. Leaving the context retires the worker, including on failure.

## Repeat with PostgreSQL

With Docker running Linux containers, run `examples/postgres/run.sh`. The [delegation test](../postgres/test_postgres.py#L161) follows the eight direct tests. The host uses a restricted reader and checks PostgreSQL counters serially. Both workers run without networking. After the owner changes alpha from east to north, A adds zero reads and B adds one with a false finding. Cancellation during another read adds one lookup and releases nothing. A fresh review succeeds and a copied old handle adds zero reads.

This path uses the same fixed specialist. The separate [live model walkthrough](../postgres/README.md) tests tool selection with preselected workers.

## Tradeoffs

- Each approval owns one in-memory authority and one host binding. This reuses the existing authorization rules and isolates peers. It provides no shared revocation store across machines. Restart loses retry history.
- The specialist program is fixed. Its inputs cannot select code or launch further workers. Local processes still trust the host and are unsuitable for hostile code.
- A boolean limits what the reviewer receives. It cannot prove an arbitrary worker computed the answer honestly. A remote delivery channel would need its own recipient authentication and delivery guarantees.

## Did the checks catch deliberately broken behavior?

These local experiments changed one safeguard at a time in disposable copies of [95e1ffb](https://github.com/tyree88/ephemeral-agents/tree/95e1ffb5a10ac96b13b27f19fc87c53f7c0c9cfe). Only an expected assertion failure counted. CI runs the intact code.

| Deliberate change | Failing check | Observed consequence |
| --- | --- | --- |
| Permit discovery to approve itself | [test_independent_owner](https://github.com/tyree88/ephemeral-agents/blob/95e1ffb5a10ac96b13b27f19fc87c53f7c0c9cfe/tests/test_delegation.py#L24) | The owner check accepted the requester. |
| Remove the launch reservation check | [test_one_launch](https://github.com/tyree88/ephemeral-agents/blob/95e1ffb5a10ac96b13b27f19fc87c53f7c0c9cfe/tests/test_delegation.py#L63) | Four launcher calls for one approval. Counting successful starts alone initially missed this. |
| Always return the assigned alias from the verifier | [test_binding](https://github.com/tyree88/ephemeral-agents/blob/95e1ffb5a10ac96b13b27f19fc87c53f7c0c9cfe/tests/test_delegation.py#L158) | A peer channel could read using A’s handle. |
| Skip the final completion decision | [test_late_result](https://github.com/tyree88/ephemeral-agents/blob/95e1ffb5a10ac96b13b27f19fc87c53f7c0c9cfe/tests/test_delegation.py#L229) | Both cancellation and expiry after assessment allowed a late finding. |

## Local model specialist

Complete the [Qwen setup](../postgres/README.md#run-the-agent) and start Docker. From the repository root run `python3 -m examples.delegation.live`. The host starts its own loopback server with the cached weights. A networkless worker asks Qwen to select a tool and classify the filtered response. No API key is used.
