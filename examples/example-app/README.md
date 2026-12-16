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
