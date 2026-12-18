# SQLite recovery experiment

## Compare the stores

Start in a clean checkout on macOS or Linux with Python 3.12 and its standard SQLite module. From the repository root, run each command separately. No Cargo, network, provider credentials or model weights are needed.

```sh
PYTHONPATH=tests python3 -B -m unittest test_authorization.AuthorizationTests -v
python3 -B -m unittest discover -s tests -p 'test_sqlite*' -v
python3 -m unittest discover -s tests -v
```

| Contract | Host | Store | Decision engine | What to observe |
| --- | --- | --- | --- | --- |
| [#106](https://github.com/tyree88/ephemeral-agents/issues/106) | Python | Memory | Python | A live retry keeps the deadline. After restart old handles fail and history is gone. |
| [#112](https://github.com/tyree88/ephemeral-agents/issues/112) | Python | Memory and SQLite in separate runs | Python | Both pass [T1–T9](../SPEC.md#persistent-authorization-and-recovery). SQLite also checks a competing host and exits on both sides of commit. |
| [#113](https://github.com/tyree88/ephemeral-agents/issues/113) | Python with Node supervisor | SQLite | Python | New processes use the same synthetic authority file across steps. Provider reads and publication are measured separately. |

On the M7 reference revision [db3bcfa](https://github.com/tyree88/ephemeral-agents/commit/db3bcfa98f43ef56b08442eb5e608b71b62e0b1a) the commands cover 22 memory cases, 50 SQLite cases and 122 total tests. The first two groups are included in the full suite. Look for the paused read, exact deadline, replacement worker and pending release regressions. A crash before approval commit leaves zero approvals. An exit after commit but before reply leaves one receipt and no inherited handle.

## Run the Playground check

Use Node 26, npm and the same Python installation. Start the [local Playground](../README.md#try-it-locally) and open [Explore SQLite recovery](http://127.0.0.1:3100/recovery). This owner view shares the Playground session but keeps its own history. Opening the page alone starts no worker. The default investigation continues to use memory.

| Owner action | Provider reads in this step | Findings published | Check |
| --- | ---: | ---: | --- |
| Approve one read and revoke | 1 | 0 | The original receipt shows approval and revocation. |
| Restart and retry | 0 | 0 | A new worker cannot use the old key or receipt. Reloading preserves the owner view without repeating the operation. |
| Test conflicting history | 0 | 0 | Only a copy has a conflicting active row. That copy stays blocked. |
| Approve a new read and publish | 1 | 1 | On the original store a different assignment completes. Only the verified new finding reaches the owner. |

Each row ends with the host stopped and no active permission. A new browser session begins with no receipt. To reproduce the [browser assertions](../examples/example-app/test/playground.spec.mjs) after stopping the dev server, run the following from the repository root. Use the installed Chrome channel as shown or install Playwright Chromium with `npx playwright install chromium` and omit the channel variable.

```sh
cd examples/example-app
npm ci
npm test
npm run build
CHROME_CHANNEL=chrome npm run browser -- --grep 'SQLite receipt'
```

The synthetic provider is separate from the authorization database. The [supervisor](../examples/example-app/runtime/recovery.mjs) creates a private `ea-recovery-*` directory under Node’s `os.tmpdir()` on the first step. It holds `original.db`, the conflict fixture `copy.db` and their host lock files. The server keeps the owner view in memory. Session expiry after one hour or clean shutdown removes the temporary directory. A sudden server exit can leave restricted files behind. No browser command selects a file path or reconnects to an abandoned database.

## Reconcile a dispute

The default backend remains in memory. This private fixture assumes one trusted POSIX host, a protected local directory, one canonical database path without hard links, and cooperative writers. Keep the lock file in place. Do not fork a running authority. Each operation opens a connection within the same host generation.

Startup and each protected transaction independently replay the full v1 journal under the SQLite writer lock. This deliberately trades throughput for a simple consistency check. An allowed invocation can lack a release. An authorization record proves neither provider execution nor delivery.

On disagreement the host stops all work and records a restricted copy of the conflicting rows. If storage itself fails, keep the store offline for investigation. The host authenticates the reviewer and reconciler separately and supplies their aliases. Both permission sets default to empty. Keep dispute evidence private.

Reconciliation is a trusted operator procedure outside the browser. The private fixture accepts host-supplied `reviewers` and `reconcilers` at startup. The [repair regression](../tests/test_sqlite_authorization.py) uses synthetic identities and a known original state. Real repairs require independent evidence.

1. A reviewer inspects the dispute through `history(actor)` on the fenced host. Shut down the host before offline maintenance. Preserve the original file and use independent trusted evidence to repair the working tables offline. Never infer permission from a surviving active row. If the history cannot be established, leave the store fenced.
2. On restart the unresolved dispute still blocks work. A reconciler calls `reconcile(actor, dispute_id)` to attest the repair. Replay must succeed before the actor and time commit. The current host remains fenced.
3. Shut down the authority and retire its worker bindings. Start a fresh Host and authority, verify a new execution channel and require fresh owner approval with a new request key. Never attach the new authority to an old verifier. Execution authentication is a host responsibility. SQLite stores no live bindings.

A missing tail can leave a valid prefix if the sequence and rows roll back together. Local replay cannot detect coordinated rollback, prove historical policy, or recover keys erased from all evidence. It provides no external checkpoint or distributed guarantee. Prior-generation rows never recreate handles or deliver pending results.

## Limits of the evidence

The [optional Rust binding](../rust/README.md) evaluates individual decisions under Python supervision. For a supported SQLite migration, [#139](https://github.com/tyree88/ephemeral-agents/issues/139) requires #112, #114, #128 and #135. Repeat the shared contract, crash and contention cases and this browser walkthrough against the Rust host before switching. The local experiment offers neither automatic resumption nor distributed recovery.
