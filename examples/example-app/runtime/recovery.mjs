import { copyFile, mkdtemp, rm } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { openHost } from './bridge.mjs'

function check(ok) {
  if (!ok) throw new Error('Recovery observation unavailable')
}

// Only the session owner can advance these fixed synthetic steps. No client
// supplies a database path, assignment, worker identity or approval key.
export class Recovery {
  rows = []
  pending = null
  failed = false

  async snapshot() {
    // A reload during a turn must wait for host shutdown and the committed row.
    await this.pending?.catch(() => {})
    return { rows: [...this.rows], failed: this.failed }
  }

  async advance(action) {
    if (this.pending || this.failed || action !== ['initial', 'retry', 'conflict', 'fresh'][this.rows.length] || !action) return false
    this.pending = this.observe(action)
    try {
      this.rows.push(await this.pending)
    } catch {
      this.failed = true
    } finally {
      this.pending = null
    }
    return true
  }

  async observe(action) {
    this.dir ??= await mkdtemp(join(tmpdir(), 'ea-recovery-'))
    const original = join(this.dir, 'original.db')
    const conflict = action === 'conflict'
    const recoveryFile = conflict ? join(this.dir, 'copy.db') : original
    if (conflict) await copyFile(original, recoveryFile)
    const host = await openHost({ recoveryFile, conflict })
    try {
      const alias = 'a'
      const resource = 'alpha'
      await host.start(alias)
      const approve = key => host.command('approve', { alias, resource, key })
      const read = key => host.read(alias, key, resource)
      if (action === 'initial' || action === 'fresh') {
        check((await approve(action)).approved)
        const result = await read(action)
        check(result.reads === 1 && result.released && result.matchesEast === true)
        if (action === 'initial') {
          check((await host.command('cancel', { key: action })).state === 'cancelled')
          this.reference = (await host.command('receipt')).reference
          check(/^[0-9a-f]{24}$/.test(this.reference))
          return { action, reads: result.reads, published: false, reference: this.reference }
        }
        const publication = await host.command('publish', {
          alias, key: action, request: result.request, claim: result.matchesEast,
        })
        check(publication.published === true)
        return { action, reads: result.reads, published: true }
      }

      check((await host.command('receipt')).reference === this.reference)
      check((await approve(conflict ? 'probe' : 'initial')).rejected)
      const attempt = await read('receipt')
      check(attempt.denied && !attempt.released && attempt.reads === 0 && !attempt.disconnected)
      check(Boolean(attempt.blocked) === conflict)
      const publication = await host.command('publish', { alias, key: 'receipt', claim: true, request: attempt.request })
      check(publication.rejected)
      return { action, reads: attempt.reads, published: false }
    } finally {
      await host.close()
    }
  }

  async close() {
    await this.pending?.catch(() => {})
    if (this.dir) await rm(this.dir, { recursive: true, force: true })
  }
}
