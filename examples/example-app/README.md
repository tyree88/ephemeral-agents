# Ephemeral Agents Playground

A local application owns the agent lifecycle. The [Python authorization core](../../authorization.py) decides which reads are allowed. All inventory is synthetic.

## Try a guided review in the terminal

Use macOS or Linux, Node 26, npm and Python 3.12. From this directory run

```sh
npm ci
npm run guided
npm test
```

No weights, cloud service, database or A2A installation is required for these commands. The CLI proposes alpha, starts a real worker, observes zero reads before approval and one after approval, checks the finding and waits for exit. Run `node /absolute/path/to/examples/example-app/guided.mjs` from any working directory.

## Connect an agent

1. In [agent.mjs](runtime/agent.mjs), register a lookup with the Vercel AI SDK tool helper and a strict Zod resource schema. The same deterministic turn accepts either a test lookup or a socket adapter. Discovery sees only inventory labels.
2. The Node [supervisor](runtime/supervisor.mjs) forks [worker.mjs](runtime/worker.mjs) with empty environment and a private socket address. It owns shutdown, and discards a failed turn's connection. Only the trusted control plane can approve work.
3. The [bridge](runtime/bridge.mjs) separately starts [host.py](runtime/host.py). Its private control pipe carries registrations and owner commands. The worker's socket accepts only a resource. The host checks the connecting PID and UID against the supervised process, reserves that connection and alias, and retains the handle. The worker gets a filtered region or denial.
4. The host checks the finding against the released evidence and commits completion before publication. A process can serve multiple assignments. Only the supervisor decides when to retire it.

The local demo trusts the OS, operator, supervisor, example code and installed dependencies. Use one PID namespace. Linux uses SO_PEERCRED and macOS uses LOCAL_PEERPID and LOCAL_PEERCRED. No passing sockets between workers. A socket proves the connecting peer, not code integrity. This is not a sandbox for hostile same-user programs. The [contract](../../docs/bring-your-own-agent.md) explains the boundaries.

## Explore the browser

Run `npm run dev` and open [the Playground](http://127.0.0.1:3100). Choose **In memory** first. Start the investigation and approve both agents. Select either worker to inspect its identity, assignment and release count. Expand an event to see sanitized JSON.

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

The last command starts the production build locally on ports 3111–3114 with separate test listeners for expiry, authority failure and an unconfirmed shutdown. Run `npm run browser` without PLAY_DB for the in-memory cases only. No fault commands are accepted from the browser. Use `npm start` after a build to serve the application on port 3100.
