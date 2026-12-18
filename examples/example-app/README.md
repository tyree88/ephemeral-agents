# Ephemeral Agents Playground

A local application owns the agent lifecycle. The [Python authorization core](../../authorization.py) decides which reads are allowed. All inventory is synthetic.

## Explore SQLite recovery

With the local Playground running, select **Explore SQLite recovery** or visit [/recovery](http://127.0.0.1:3100/recovery). Use the synthetic owner controls to approve one read and revoke, retry after restart, test conflicting history on a separate copy, then approve a new read and publish on the original store. Expect read counts of 1, 0, 0 and 1. Only the final check publishes. A blocked copy stays blocked. This walkthrough does not repair it.

Every step starts and stops a Python host and a verified worker. Only the owner sees a historical reference. A denied worker receives a generic refusal. Reloading shows the same session's recorded observations without running a step. A new browser session starts empty. Temporary files last at most until normal session expiry or clean server shutdown. An abrupt server exit can leave synthetic files behind. This is a local POSIX fixture with Python decisions. Guided investigations still default to memory.

See the [clean checkout walkthrough](../../docs/sqlite-recovery.md) for file locations, the browser test and operator reconciliation.

## Try a guided review in the terminal

Use macOS or Linux, Node 26, npm and Python 3.12. From this directory run

```sh
npm ci
npm run guided
npm test
```

The recovery tests use temporary SQLite files through Python’s standard library. These commands require no model weights, cloud service, database server or A2A installation. The CLI proposes alpha, starts a real worker, observes zero reads before approval and one after approval, checks the finding and waits for exit. Run `node /absolute/path/to/examples/example-app/guided.mjs` from any working directory.

## Connect an agent

1. In [agent.mjs](runtime/agent.mjs), register a lookup with the Vercel AI SDK tool helper and a strict Zod resource schema. The same deterministic turn accepts either a test lookup or a socket adapter. Discovery sees only inventory labels.
2. The Node [supervisor](runtime/supervisor.mjs) forks [worker.mjs](runtime/worker.mjs) with empty environment and a private socket address. It owns shutdown, and discards a failed turn's connection. Only the trusted control plane can approve work.
3. The [bridge](runtime/bridge.mjs) separately starts [host.py](runtime/host.py). Its private control pipe carries registrations and owner commands. The worker requests one resource. In live mode the host also relays bounded tool selection and assessment messages. The host checks the connecting PID and UID against the supervised process, reserves that connection and alias, and retains the handle. The worker gets one filtered field (region or status) or a denial.
4. The host checks the finding against the released evidence and commits completion before publication. A process can serve multiple assignments. Only the supervisor decides when to retire it.

The local demo trusts the OS, operator, supervisor, example code and installed dependencies. Use one PID namespace. Linux uses SO_PEERCRED and macOS uses LOCAL_PEERPID and LOCAL_PEERCRED. No passing sockets between workers. A socket proves the connecting peer, not code integrity. This is not a sandbox for hostile same-user programs. The [contract](../../docs/bring-your-own-agent.md) explains the boundaries.

## Explore the browser

Run `npm run dev` and open [the Playground](http://127.0.0.1:3100). Choose **In memory** first. Start the investigation and approve both agents. Select either worker to inspect its identity, assignment and release count. Expand an event to see sanitized JSON.

Choose an **Example** before starting. Once the workers exit, **Next example** controls the next run. The map and history still show the completed run until you start another.

| Guided example | Agent A | Agent B | Try this |
| --- | --- | --- | --- |
| Storage region review | Check whether alpha is in the east | Check the same location independently | Revoke A and compare read counts |
| Release readiness | Check whether the build passed | Check whether the last backup is at most 24 hours old | Publish both. A stale backup holds the release even with a passing build |
| Order fulfillment | Check for at least 3 units | Check for an open pickup slot today | Revoke during lookup. A pickup slot alone cannot confirm shipment |

These are read-only exercises with synthetic data. Guided workers run deterministic checks. Storage supports PostgreSQL. All three examples support Live Qwen. For release and order reviews, the [host](runtime/host.py) gives each worker a different resource, fixes which field can leave the tool and independently checks the [worker’s answer](runtime/agent.mjs). A negative finding counts as a result. A withheld finding leaves the review incomplete.

1. Run both checks. Each worker has one read.
2. Revoke A before publishing. Its pending finding stays private, but its earlier read still counts.
3. Retry both checks. A is denied and B delivers its finding. Reapprove A, run it again, then stop both workers.
4. In a fresh run, try revoking during the lookup. Compare the number of reads with the number of releases. A read can happen without a result leaving the tool.

The UI uses a local, random, HTTP-only owner session per browser profile. Keep the server on loopback. Anyone with access to the local server can start their own disposable lab. The session protects one run from another. It does not authenticate a human to a production account. A refresh recovers the same journal. A run times out after ten minutes. Confirm shutdown before quitting the server.

### Optional PostgreSQL

Start Docker with Linux containers and choose **PostgreSQL**. The trusted host starts one disposable database and a separate reader on an internal network. Each worker checks that it cannot connect directly to the database IP before registration. A reachable database stops the demonstration. A failed probe is limited evidence. Workers retain ordinary local process capabilities, including host networking and filesystem access. Use only this trusted example code.

The operator creates a NOLOGIN role per request. Each marker binds the worker alias and random public request ID. A restricted reader assumes the marker role and queries the region view. The host reconciles PostgreSQL statement statistics against the full expected set after each decision. This makes attribution testable at the cost of extra SQL and setup. Two workers can dispatch together, while the host serializes decisions. This lab measures effects, not throughput.

### Developer verification

Run the commands in this directory. Install Chromium with `npx playwright install chromium` or set `CHROME_CHANNEL=chrome` for installed Chrome.

```sh
npm test
npm run postgres
npm run build
PLAY_DB=1 npm run browser
```

The last command starts the production build locally on ports 3111–3117 with separate test listeners for expiry, authority failure, unconfirmed shutdown and injected release assessments. Run `npm run browser` without PLAY_DB or PLAY_LIVE for offline cases only. The recovery page can trigger a fixed conflict on its own temporary copy. The browser cannot supply a fault, clock value or database path. Use `npm start` after a build to serve the application on port 3100.

## Live Qwen

Use the [pinned Qwen3 0.6B instructions](../postgres/README.md#run-the-agent) from the repository root. Install llama-server and verify the model checksum. The Playground checks the file at `.scratch/qwen.gguf` or the absolute path in `EA_MODEL`. It starts its own loopback model server. There is no hosted inference or automatic download.

### Order fulfillment

Choose **Order fulfillment** and **Guided** or **Live Qwen**. Select **Request 3 units** under **Test data**. Start the investigation, approve both workers, then run both checks. Stock has two units and pickup has one slot. When both findings verify, choose **Publish both**. The order cannot ship today. Nothing is ordered, reserved or shipped.

Start a new run with **Request 2 units**. Stock now meets the request. Repeat with **Request 2 units · pickup closed** to see the independent pickup check block shipment. The host fixes each preset at startup. Refreshing restores that run. A model can propose the two listed checks and select a tool for its assignment. It cannot change the quantity, authorize a read or publish its answer.

Try revoking A during a lookup. Check the journal for a read followed by revocation and a withheld result. B can still finish. A missing finding leaves the decision inconclusive. Choose **Stop workers**.

In a separate run, approve both and choose **Revoke A first**, then **Retry both checks**. A makes no new read. Choose **Reapprove A** and **Run A again** to see the same worker use a fresh assignment.

### Release readiness

Select **Release readiness** and **Live Qwen**. This path needs no Docker. The host gives the model only the names of the two required checks for discovery. A valid proposal must include both exactly once. You approve the pair together. The host binds each worker to its own assignment and serializes their reads.

- Start with **24-hour backup**. Approve both, run both checks and choose **Publish both** when both answers are verified. Exactly 24 hours meets the limit.
- Repeat with **32-hour backup**. A correct negative answer yields a verified hold. If Qwen claims that the backup is fresh, the host withholds that answer. Choose **Publish verified finding** to keep the build result. The review remains inconclusive. No deployment occurs.
- A local model error leaves the independent peer eligible to finish. Loss of shared authority stops the run. Inspect the event history to distinguish a denied read, a released value and a published finding.

Run `npm run eval:release` for a direct model probe without workers. In one pinned Qwen3 0.6B run, 10 of 14 answers matched the host rule. Both prompts misclassified 32 hours. Business wording also missed 25 and 48 hours. This small fixture measures prompt sensitivity. The [relay tests](test/relay.py) independently inject a wrong answer and prove the host refuses publication. The [live tests](test/live.mjs) accept either a verified hold or an isolated contradiction for the stale backup.

Also try **25-hour backup** and **Failed build · 24-hour backup**. Each should hold the release for a different reason when both checks verify.

### Storage review

Select **Live Qwen**, then **Original row** or **Changed row**. Live storage requires Docker. The changed fixture moves alpha from east to north. The list-only planner proposes a review. The example requests two workers for comparison. Each specialist asks Qwen to select a tool and assess an admitted result. Python checks the answer against the same lookup before publication. Missing weights, malformed calls or timeouts make the run inconclusive. End the run to switch modes.

From the example directory, run the headless evaluation and the combined browser suite after building.

```sh
npm run build
npm run live
PLAY_DB=1 PLAY_LIVE=1 npm run browser
```

### What to look for

![Guided comparison after A loses permission while B completes](../../docs/playground-comparison.png)

The browser shows the last confirmed state. Expand events to correlate the random request ID with the tool decision, read, release and publication. A revoked assignment stays revoked when the same worker receives a new one.

| Observation in each live comparison | SQL reads added | Result |
| --- | ---: | --- |
| A reads | 1 | Region released, finding later withheld |
| B reads | 1 | Region released |
| A retries after revocation | 0 | Denied |
| B retries | 1 | Finding published |
| A receives fresh approval and retries | 1 | Finding published |

Both test rows produced five model tool selections, four assessments and two published findings per run on the local test machine. Both findings matched east on the original row and neither did on the changed row. These are bounded classification checks. They do not measure general investigation quality. Unlike the earlier [concurrency evaluation](../delegation/EVALUATION.md), both workers share one database. They have separate socket bindings. The supervisor serializes tool decisions.

### Reproduce the M6 check

From a clean checkout run `python3 -m unittest discover -s tests` at the root. In `examples/example-app` run `npm ci`, `npm run guided`, `npm test`, `npm run build` and `npm run browser` without weights or live flags. Then configure the pinned model and Docker as above and run these commands in sequence.

```sh
npm run eval:release
npm run postgres
npm run live
PLAY_DB=1 PLAY_LIVE=1 npm run browser
```

In the [M6 run](https://github.com/tyree88/ephemeral-agents/pull/115), 58 core, 41 Node and 8 relay tests passed. Offline Chrome passed 19 and skipped 13 optional cases. The PostgreSQL test, 9 live tests and all 32 full browser cases passed with zero failures or skips in the full run. Docker container and network IDs matched before and after.

- **Verified** — Live storage reflected both fixture regions. A 24-hour backup met the rule. Two units failed a three-unit request even with pickup available.
- **Inconclusive** — In focused live and browser repeats, Qwen misclassified the 32-hour backup. The host withheld the contradiction. Only the verified build finding was published.
- **Injected failures** — Controlled tests exercise contradictions, malformed replies and timeouts separately from model behavior. Passing a test can mean a decision was correctly withheld.

### What stays local

The Next.js application, host and worker processes run on one machine. The example was exercised on macOS with Node 26, Python 3.12, Chrome and Docker Desktop. Native Linux peer credential handling is included. On hosts that can reach the internal database IP directly the worker exits during its connectivity check. Keep this example local. The socket and browser session do not establish remote workload or human identity.

The run owns only its child processes and disposable database. Use **Stop workers** or **End run** when available. Look for the two exit events and a running count of zero. The server removes the fixture containers and their network when the host closes. Stop the local server with Ctrl+C. An abrupt machine or supervisor failure can leave Docker resources behind.
