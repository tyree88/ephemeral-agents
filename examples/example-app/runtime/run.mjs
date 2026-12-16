import { discover } from './agent.mjs'
import { openHost } from './bridge.mjs'

export const actions = {
  proposal: ['approve', 'deny'],
  ready: ['read', 'revoke', 'race'],
  raced: ['finish'],
  observed: ['revoke', 'publish'],
  revoked: ['retry'],
  compared: ['renew', 'finish'],
  renewed: ['readAgain'],
  delivered: ['finish'],
  failed: ['finish'],
  finished: [],
}

export class Investigation {
  id = crypto.randomUUID()
  phase = 'starting'
  events = []
  listeners = new Set()
  workers = {}
  busy = false
  provider = 'Synthetic'
  mode = 'Guided'

  emit(kind, alias, details = {}) {
    // Each snapshot is assembled from public fields. Never spread a host response here.
    const event = structuredClone({
      run: this.id, seq: this.events.length + 1, at: Date.now(), kind, alias,
      phase: this.phase, workers: this.workers, provider: this.provider, mode: this.mode,
      request: details.request, reason: details.reason,
    })
    this.events.push(event)
    for (const listener of this.listeners) listener(event)
  }

  async begin(provider = 'Synthetic') {
    this.provider = provider
    const [resource] = discover([{ resource: 'alpha', status: 'unknown' }])
    if (resource !== 'alpha') throw new Error('No proposal')
    this.phase = 'proposal'
    this.emit('proposed')
    this.timer = setTimeout(() => this.expire(), 600_000)
    this.timer.unref()
  }

  async expire() {
    if (this.busy) {
      this.timer = setTimeout(() => this.expire(), 1000)
      return
    }
    if (this.phase !== 'finished') await this.act('finish', this.events.length, true)
  }

  async grant(alias) {
    const worker = this.workers[alias]
    worker.version++
    const key = this.key(alias)
    const result = await this.host.command('approve', { alias, key, resource: 'alpha' })
    if (!result.approved) throw new Error('Approval failed')
    worker.permission = 'Active'
    worker.deadline = result.deadline
    this.emit('granted', alias)
  }

  key(alias) { return alias + '-' + this.workers[alias].version }

  async launch(alias) {
    await this.host.start(alias, () => {
      this.workers[alias] = { execution: 'Running', identity: 'Pending', permission: 'None',
        reads: 0, releases: 0, version: 0 }
      this.emit('started', alias)
    })
    this.workers[alias].identity = 'Verified'
    this.emit('bound', alias)
    await this.grant(alias)
  }

  async read(alias, checkpoint) {
    const worker = this.workers[alias]
    const result = await this.host.read(alias, this.key(alias), 'alpha', checkpoint)
    this.emit(result.reads ? 'allowed' : 'denied', alias, result)
    if (result.reads) {
      worker.reads += result.reads
      this.emit('lookup', alias, result)
    }
    if (result.reason === 'cancelled' && result.reads) {
      worker.permission = 'Revoked'
      this.emit('revoked', alias)
      this.emit('blockedRelease', alias, result)
    }
    if (result.released) {
      worker.releases++
      this.claims.set(alias, { claim: result.matchesEast, request: result.request })
      this.emit('released', alias, result)
    } else if (result.reason !== 'cancelled') {
      throw new Error('Unexpected denial')
    }
  }

  async publish(alias) {
    if (!this.claims.has(alias)) return
    const { claim, request } = this.claims.get(alias)
    this.claims.delete(alias)
    const result = await this.host.command('publish', { alias, key: this.key(alias), claim, request })
    if (result.rejected) throw new Error('Invalid finding')
    const worker = this.workers[alias]
    if (result.published) {
      worker.finding = claim
      worker.permission = 'Completed'
    }
    this.emit(result.published ? 'published' : 'withheld', alias)
  }

  async finish() {
    clearTimeout(this.timer)
    for (const [alias, worker] of Object.entries(this.workers)) {
      if (worker.execution === 'Exited') continue
      try {
        if (worker.permission === 'Active') await this.revoke(alias)
        if (await this.host.stop(alias) !== 0) throw new Error('Unexpected exit')
        worker.execution = 'Exited'
        worker.identity = 'Retired'
        this.emit('exited', alias)
      } catch {
        worker.execution = 'Unknown'
        worker.identity = 'Unknown'
        this.emit('exitFailed', alias)
      }
    }
    await this.host?.close()
    this.phase = 'finished'
  }

  async revoke(alias) {
    const result = await this.host.command('cancel', { key: this.key(alias) })
    if (result.state !== 'cancelled') throw new Error('Could not revoke')
    this.workers[alias].permission = 'Revoked'
    this.emit('revoked', alias)
  }

  async act(action, seq, cleanup = false) {
    if (this.busy || seq !== this.events.length ||
        (!cleanup && !actions[this.phase]?.includes(action))) return false
    this.busy = true
    try {
      switch (action) {
        case 'deny':
          this.emit('declined')
          await this.finish()
          break
        case 'approve':
          this.emit('approved')
          this.host = await openHost({ postgres: this.provider === 'PostgreSQL' })
          this.claims = new Map()
          for (const alias of ['a', 'b']) await this.launch(alias)
          this.phase = 'ready'
          break
        case 'race':
          await this.read('a', 'afterSQL')
          await this.read('b')
          await this.publish('b')
          this.phase = 'raced'
          break
        case 'read':
          await this.read('a')
          await this.read('b')
          this.phase = 'observed'
          break
        case 'revoke':
          await this.revoke('a')
          await this.publish('a')
          this.phase = 'revoked'
          break
        case 'retry':
          await this.read('a')
          await this.read('b')
          await this.publish('b')
          this.phase = 'compared'
          break
        case 'renew':
          await this.grant('a')
          this.phase = 'renewed'
          break
        case 'readAgain':
          await this.read('a')
          await this.publish('a')
          this.phase = 'delivered'
          break
        case 'publish':
          await this.publish('a')
          await this.publish('b')
          this.phase = 'delivered'
          break
        case 'finish':
          await this.finish()
          break
      }
    } catch {
      this.phase = 'failed'
      this.emit('failure')
    } finally {
      this.busy = false
      this.emit('checkpoint')
    }
    return true
  }
}
