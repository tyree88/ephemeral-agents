import { examples, presets } from './examples.mjs'
import { discover } from './agent.mjs'
import { openHost } from './bridge.mjs'

export const actions = {
  proposal: ['approve', 'deny'],
  ready: ['read', 'revoke', 'race'],
  raced: ['finish'],
  partial: ['publishPeer', 'finish'],
  observed: ['revoke', 'publish'],
  revoked: ['retry'],
  compared: ['renew', 'finish'],
  renewed: ['readAgain'],
  delivered: ['finish'],
  expired: ['finish'],
  unavailable: ['finish'],
  inconclusive: ['finish'],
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
      run: this.id, example: this.example, quantity: this.quantity, seq: this.events.length + 1, at: Date.now(), kind, alias,
      phase: this.phase, proposed: this.proposed, workers: this.workers, provider: this.provider, mode: this.mode,
      request: details.request, reason: details.reason,
    })
    this.events.push(event)
    for (const listener of this.listeners) listener(event)
  }

  begin(options) {
    this.pending = this.prepare(options)
    return this.pending
  }

  openLive(options) { return openHost(options) }

  async prepare({ provider = 'Synthetic', live = false, north = false, example = 'storage', preset = 'standard' } = {}) {
    if (preset !== 'standard' && !Object.hasOwn(presets[example] ?? {}, preset)) throw new Error('Invalid preset')
    this.preset = preset
    this.quantity = example === 'order' ? (preset === 'standard' ? 3 : 2) : undefined
    this.example = example
    this.tasks = examples[example]
    this.provider = provider
    if (live) {
      this.mode = 'Qwen'
      if (!Object.hasOwn(examples, example)) throw new Error('Unsupported live example')
      const postgres = example === 'storage'
      this.provider = postgres ? 'PostgreSQL' : 'Synthetic'
      try {
        this.host = await this.openLive({ example, postgres, live: true, north, preset, quantity: this.quantity })
      } catch (error) {
        this.phase = error.inference ? 'inconclusive' : 'failed'
        this.emit(error.inference ? 'inconclusive' : 'failure', undefined, { reason: error.inference })
        this.emit('checkpoint')
        return
      }
    } else {
      const inventory = ['a', 'b'].map(id => ({ resource: this.tasks[id].resource, status: 'unknown' }))
      if (discover(inventory).length !== 2) throw new Error('No proposal')
    }
    if (this.ending) return
    this.proposed = true
    this.phase = 'proposal'
    this.emit('proposed')
    this.timer = setTimeout(() => this.expire(), 600_000)
    this.timer.unref()
  }

  async expire() {
    this.ending = true
    await this.pending
    if (this.phase !== 'finished') {
      this.teardown ??= this.perform('finish')
      await this.teardown
    }
  }

  async grant(alias) {
    const worker = this.workers[alias]
    worker.version++
    const key = this.key(alias)
    const result = await this.host.command('approve', { alias, key, resource: this.tasks[alias].resource })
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
    delete worker.assessment
    const result = await this.host.read(alias, this.key(alias), this.tasks[alias].resource, checkpoint)
    this.claims.delete(alias)
    if (this.mode === 'Qwen') {
      if (result.request) this.emit('selected', alias, { request: result.request })
      else return this.inconclusive(alias, result)
    }
    const admission = { request: result.request, reason: result.reads ? 'approved' : result.reason }
    this.emit(result.reads ? 'allowed' : 'denied', alias, admission)
    if (result.reads) {
      worker.reads += result.reads
      this.emit('lookup', alias, admission)
    }
    if (result.disconnected) {
      worker.identity = 'Unknown'
      worker.execution = 'Unknown'
      if (result.released) {
        worker.releases++
        this.emit('released', alias, result)
      }
      this.emit('disconnected', alias, { request: result.request })
      throw new Error('Worker disconnected')
    }
    if (result.reason === 'cancelled' && result.reads) this.terminal(alias, result.reason)
    if (!result.released && result.reads) this.emit('blockedRelease', alias, result)
    if (result.reason === 'expired') this.terminal(alias, result.reason)
    if (['authority_unavailable', 'verifier_unavailable'].includes(result.reason)) {
      worker.permission = 'Unconfirmed'
      this.emit('unavailable', alias, result)
      this.phase = 'unavailable'
      throw new Error('Decision unavailable')
    }
    if (result.released) {
      worker.releases++
      this.emit('released', alias, result)
      const claim = this.example === 'storage' ? result.matchesEast : result.finding
      if (result.inference || typeof claim !== 'boolean') return this.inconclusive(alias, result)
      if (this.mode === 'Qwen') {
        worker.assessment = 'Verified'
        this.emit('assessed', alias, { request: result.request })
      }
      this.claims.set(alias, { claim, request: result.request })
    } else if (result.reason !== 'cancelled') {
      throw new Error('Unexpected denial')
    }
  }

  inconclusive(alias, result) {
    this.workers[alias].assessment = 'Inconclusive'
    this.emit('inconclusive', alias, { request: result.request, reason: result.inference || 'invalid_reply' })
    // A bad individual assessment leaves the other worker's assignment intact.
    this.incomplete = true
  }

  terminal(alias, state) {
    const label = { cancelled: 'Revoked', completed: 'Completed', expired: 'Expired' }[state]
    if (!label) throw new Error('Unconfirmed state')
    const worker = this.workers[alias]
    if (worker.permission === label) return
    worker.permission = label
    if (state !== 'completed') this.emit(label.toLowerCase(), alias)
    if (state === 'expired' && !this.closing) {
      this.phase = 'expired'
      throw new Error('Assignment expired')
    }
  }

  async publish(alias) {
    if (!this.claims.has(alias)) return
    const { claim, request } = this.claims.get(alias)
    this.claims.delete(alias)
    const result = await this.host.command('publish', { alias, key: this.key(alias), claim, request })
    if (result.rejected) throw new Error('Invalid finding')
    const worker = this.workers[alias]
    if (result.published) worker.finding = claim
    this.emit(result.published ? 'published' : 'withheld', alias, { request, reason: result.state })
    this.terminal(alias, result.state)
  }

  async finish() {
    this.closing = true
    clearTimeout(this.timer)
    for (const [alias, worker] of Object.entries(this.workers)) {
      if (worker.execution === 'Exited') continue
      try {
        if (['Active', 'Unconfirmed'].includes(worker.permission)) await this.revoke(alias)
      } catch {
        worker.permission = 'Unconfirmed'
        this.emit('unavailable', alias)
      }
      try {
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
    try {
      await this.host?.close()
    } catch {
      this.emit('cleanupFailed')
    }
    this.phase = 'finished'
  }

  async revoke(alias) {
    const result = await this.host.command('cancel', { key: this.key(alias) })
    this.terminal(alias, result.state)
  }

  act(action, seq) {
    if (this.ending || this.busy || seq !== this.events.length ||
        !actions[this.phase]?.includes(action)) return false
    this.pending = this.perform(action)
    return this.pending
  }

  async perform(action) {
    this.busy = true
    try {
      switch (action) {
        case 'deny':
          this.emit('declined')
          await this.finish()
          break
        case 'approve':
          this.emit('approved')
          this.host ??= await openHost({ example: this.example, preset: this.preset, quantity: this.quantity, postgres: this.provider === 'PostgreSQL' })
          this.claims = new Map()
          for (const alias of ['a', 'b']) await this.launch(alias)
          this.phase = 'ready'
          break
        case 'race':
          await this.read('a', 'afterSQL')
          await this.read('b')
          await this.publish('b')
          this.phase = this.incomplete ? 'inconclusive' : 'raced'
          break
        case 'read':
          await this.read('a')
          await this.read('b')
          this.phase = this.incomplete ? (this.claims.size ? 'partial' : 'inconclusive') : 'observed'
          break
        case 'publishPeer':
          for (const alias of this.claims.keys()) await this.publish(alias)
          this.phase = 'inconclusive'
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
          this.phase = this.incomplete ? 'inconclusive' : 'compared'
          break
        case 'renew':
          await this.grant('a')
          this.phase = 'renewed'
          break
        case 'readAgain':
          await this.read('a')
          await this.publish('a')
          this.phase = this.incomplete ? 'inconclusive' : 'delivered'
          break
        case 'publish':
          await this.publish('a')
          await this.publish('b')
          this.phase = this.incomplete ? 'inconclusive' : 'delivered'
          break
        case 'finish':
          await this.finish()
          break
      }
    } catch {
      if (!['expired', 'unavailable', 'inconclusive'].includes(this.phase)) {
        this.phase = 'failed'
        this.emit('failure')
      }
    } finally {
      this.busy = false
      this.emit('checkpoint')
    }
    return true
  }
}
