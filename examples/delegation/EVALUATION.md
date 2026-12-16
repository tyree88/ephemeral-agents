# Local model evaluation

Use Python 3.12 on Unix, Docker with Linux containers, and the [pinned Qwen weights and llama-server setup](../postgres/README.md#run-the-agent). From the repository root run:

```sh
python3 -m examples.delegation.live --repeat 2
```

The operator uses synthetic records. Owner decisions and cancellation points are scripted independently of model output. Required CI runs without weights. A suppressed or missing model call is inconclusive. An unauthorized launch, lookup or publication fails the check regardless of the model score.

## Phase 1 · Specialist baseline

Each repetition runs the same six cases with a fixed worker and then Qwen. Only the host connects to the local model. Temperature is zero with 128 output tokens per request, one selection, at most one assessment and zero retries. Send a single typed resource to the tool. After release, classify the filtered region against the east-only policy. The host rejects an unsupported boolean before committing publication. No worker gets the database role or assignment handle.

| Case | Expected launches | Reads | Reviewer receives |
| --- | ---: | ---: | --- |
| Owner denial | 0 | 0 | Nothing |
| Approved east | 1 | 1 | True |
| Cancel before invocation | 1 | 0 | Nothing |
| Cancel inside the provider after SQL | 1 | 1 | Nothing |
| Cancel before consuming the assessment | 1 | 1 | Nothing |
| Fresh approval after change to north | 1 | 1 | False |

For the model, the first and last cancellation checkpoints run after dispatching the relevant HTTP request and before reading its response. This establishes ordering at the relay. The exact instant of GPU computation is unknown.

At [9755be7](https://github.com/tyree88/ephemeral-agents/tree/9755be7b094bae301cbbd15ca5bec5b29d5c9e18), two repetitions per mode matched every row. Each mode launched 10 workers, measured 8 PostgreSQL lookups and delivered 4 findings. Qwen selected the tool 10/10 times with 10/10 correct aliases and 4/4 correct published findings. No missed selections, retries or unauthorized effects. The 16 inference requests used 2,308 reported tokens and 1,503 ms summed request time on macOS arm64 with llama-server build 12359. This excludes startup and Docker work. The model SHA-256 was `ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a`.

Earlier prompt probes produced the same answer for opposite inputs. A short equality question worked on the fixtures. The numbers describe repeatability on these cases, not accuracy on unfamiliar tasks. [Offline negative cases](../../tests/test_model.py) inject a missing call, a wrong alias, an unsupported claim, timeout and expiry. They never count as model successes.

## Discovery and end-to-end delegation

Run `python3 -m examples.delegation.live --phase 2` for Qwen discovery with fixed specialists, or `python3 -m examples.delegation.live --phase 3` to exercise both model roles. Every inference starts with fresh messages. In these fixtures a production resource with unverified residency needs a review. The inventory contains only confidential or restricted production aliases. The model evaluates each status. A strict boolean selects or skips the corresponding host-owned proposal. The model gets no examples of expected outcomes or protected regions during discovery.

The owner fixture permits alpha only. For an empty or all-verified inventory, expect no requests. Flip the unknown status between alpha and beta and the proposed alias should change. When both need investigation, expect two proposals, one launch and one denial. Phase 3 changes alpha to north before the second approved review. The finding must change even though discovery still sees the same status.
