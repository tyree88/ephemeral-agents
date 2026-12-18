# SQLite recovery experiment

The default backend remains in memory. This private fixture assumes one trusted POSIX host, a protected local directory, one canonical database path without hard links, and cooperative writers. Keep the lock file in place. Do not fork a running authority. Each operation opens a connection within the same host generation.

Startup and each protected transaction independently replay the full v1 journal under the SQLite writer lock. This deliberately trades throughput for a simple consistency check. An allowed invocation can lack a release. An authorization record proves neither provider execution nor delivery.

On disagreement the host stops all work and records a restricted copy of the conflicting rows. If storage itself fails, keep the store offline for investigation. The host authenticates the reviewer and reconciler separately and supplies their aliases. Both permission sets default to empty. Keep dispute evidence private.

1. A reviewer inspects the dispute. Preserve the original file and use independent trusted evidence to repair the working tables offline. Never infer permission from a surviving active row. If the history cannot be established, leave the store fenced.
2. On restart the unresolved dispute still blocks work. A reconciler attests the repair by dispute ID. Replay must succeed before the actor and time commit. The current host remains fenced.
3. Shut down the authority and retire its worker bindings. Start a fresh Host and authority, verify a new execution channel and require fresh owner approval with a new request key. Never attach the new authority to an old verifier. Execution authentication is a host responsibility. SQLite stores no live bindings.

A missing tail can leave a valid prefix if the sequence and rows roll back together. Local replay cannot detect coordinated rollback, prove historical policy, or recover keys erased from all evidence. It provides no external checkpoint or distributed guarantee. Prior-generation rows never recreate handles or deliver pending results.
