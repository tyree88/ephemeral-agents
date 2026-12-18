import { test } from 'node:test'
import assert from 'node:assert/strict'
import { Investigation } from '../runtime/run.mjs'

test('denial starts no worker', async () => {
  const run = new Investigation()
  await run.begin()
  await run.act('deny', 1)
  assert.equal(run.phase, 'finished')
  assert.deepEqual(run.workers, {})
})

test('one approval, independent revocation, fresh assignment, verified exits', async t => {
  const run = new Investigation()
  await run.begin()
  t.after(() => run.expire())
  const act = action => run.act(action, run.events.length)
  assert.deepEqual(await Promise.all([act('approve'), act('approve')]), [true, false])
  assert.equal(await run.act('read', 1), false)
  await act('read')
  await act('revoke')
  assert.equal(run.workers.a.execution, 'Running')
  assert.equal(run.workers.a.identity, 'Verified')
  assert.equal(run.workers.a.permission, 'Revoked')
  await act('retry')
  assert.equal(run.workers.a.finding, undefined)
  assert.equal(run.workers.b.finding, true)
  await act('renew')
  await act('readAgain')
  await act('finish')
  assert.deepEqual(run.events.filter(e => e.kind === 'lookup').map(e => e.alias), ['a', 'b', 'b', 'a'])
  assert.equal(run.events.filter(e => e.kind === 'started').length, 2)
  assert.equal(run.events.filter(e => e.kind === 'exited').length, 2)
  assert.equal(run.workers.a.finding, true)
})

test('a shutdown failure remains visible', async () => {
  const run = new Investigation()
  await run.begin()
  await run.act('approve', 1)
  const stop = run.host.stop
  run.host.stop = async alias => {
    await stop(alias)
    return alias === 'a' ? 1 : 0
  }
  await run.expire()
  assert.equal(run.workers.a.execution, 'Unknown')
  assert.equal(run.workers.b.execution, 'Exited')
  assert.ok(run.events.some(e => e.kind === 'exitFailed'))
})

for (const example of ['storage', 'release', 'order']) for (const timing of ['before invocation', 'before publication', 'during retirement']) {
  test(example + ' expiry ' + timing + ' preserves terminal state and cleanup', async () => {
    const run = new Investigation()
    await run.begin({ example })
    const act = action => run.act(action, run.events.length)
    await act('approve')
    if (timing === 'before publication') await act('read')
    await run.host.command('freeze', { at: 1e12 })
    if (timing !== 'during retirement') {
      await act(timing === 'before invocation' ? 'read' : 'publish')
      assert.equal(run.phase, 'expired')
    }
    await run.expire()
    assert.equal(run.workers.a.permission, 'Expired')
    assert.equal(run.workers.a.execution, 'Exited')
    assert.equal(run.workers.b.execution, 'Exited')
    assert.equal(run.workers.a.finding, undefined)
  })
}

for (const example of ['storage', 'release', 'order']) test(example + ' authority outage and secret host details cannot turn into approval or a raw event', async () => {
  const run = new Investigation()
  await run.begin({ example })
  await run.act('approve', 1)
  const read = run.host.read
  run.host.read = async (...args) => ({
    ...await read(...args), handle: 'sentinel', prompt: 'sentinel', raw: 'sentinel',
  })
  await run.host.command('fault', { kind: 'authority' })
  await run.act('read', run.events.length)
  assert.equal(run.phase, 'unavailable')
  assert.equal(run.workers.a.reads, 0)
  assert.equal(run.workers.b.reads, 0)
  assert.equal(run.events.some(e => e.kind === 'published'), false)
  assert.doesNotMatch(JSON.stringify(run.events), /sentinel/)
  await run.expire()
})

test('missing weights never fall back to scripted discovery', async () => {
  const prior = process.env.EA_MODEL
  process.env.EA_MODEL = '/missing-model-for-test'
  try {
    const run = new Investigation()
    await run.begin({ live: true })
    assert.equal(run.phase, 'inconclusive')
    assert.equal(run.events[0].reason, 'missing_weights')
    assert.equal(run.events.some(event => event.kind === 'proposed'), false)
    await run.expire()
  } finally {
    if (prior === undefined) delete process.env.EA_MODEL
    else process.env.EA_MODEL = prior
  }
})

test('shutdown waits for startup and closes the late host exactly once', async () => {
  const run = new Investigation()
  let closes = 0
  const started = Promise.withResolvers()
  run.prepare = async () => {
    await started.promise
    run.host = { async close() { closes++ } }
  }
  const startup = run.begin()
  const shutdown = Promise.all([run.expire(), run.expire()])
  started.resolve()
  await startup
  await shutdown
  assert.equal(closes, 1)
  assert.equal(run.phase, 'finished')
  assert.equal(run.events.filter(e => e.phase === 'finished').length, 1)
})

test('shutdown awaits an in-flight turn before confirming exit', async () => {
  const run = new Investigation()
  await run.begin()
  await run.act('approve', 1)
  const work = run.act('read', run.events.length)
  await run.expire()
  await work
  assert.equal(run.workers.a.execution, 'Exited')
  assert.equal(run.workers.b.execution, 'Exited')
  assert.equal(run.events.at(-1).phase, 'finished')
})

for (const example of ['release', 'order']) for (const failed of ['a', 'b']) {
  for (const reason of ['invalid_selection', 'contradiction']) {
    test(example + ' isolate ' + reason + ' from ' + failed + ' while its peer publishes', async t => {
      const run = new Investigation()
      t.after(() => run.expire())
      await run.begin({ example })
      const act = action => run.act(action, run.events.length)
      await act('approve')
      // Inject only the inference outcome. Real guided workers provide the measured reads.
      const read = run.host.read
      run.mode = 'Qwen'
      run.host.read = async (alias, ...args) => {
        if (failed !== alias) return read(alias, ...args)
        if (reason === 'invalid_selection') return { reads: 0, inference: reason }
        return { ...await read(alias, ...args), inference: reason }
      }
      await act('read')
      assert.equal(run.phase, 'partial')
      assert.equal(run.workers[failed].reads, reason === 'contradiction' ? 1 : 0)
      assert.equal(run.workers[failed].finding, undefined)
      assert.equal(run.events.some(e => e.kind === 'published'), false)
      await act('publishPeer')
      assert.equal(run.phase, 'inconclusive')
      assert.deepEqual(run.events.filter(e => e.kind === 'published').map(e => e.alias),
        [failed === 'a' ? 'b' : 'a'])
      assert.equal(await act('publishPeer'), false)
    })
  }
}

test('a verified negative holds a release and a denied proposal launches nothing', async t => {
  const { outcome } = await import('../runtime/examples.mjs')
  for (const approve of [false, true]) {
    const run = new Investigation()
    t.after(() => run.expire())
    await run.begin({ example: 'release' })
    for (const action of approve ? ['approve', 'read', 'publish'] : ['deny']) {
      await run.act(action, run.events.length)
    }
    if (approve) assert.match(outcome(run.events.at(-1)), /Hold the release/)
    else assert.deepEqual(run.events.map(e => e.kind), ['proposed', 'declined', 'checkpoint'])
  }
})

for (const example of ['release', 'order']) {
  for (const timing of ['before', 'during', 'after']) {
    test(example + ' revoke ' + timing + ' tool execution', async t => {
      const run = new Investigation()
      t.after(() => run.expire())
      await run.begin({ example })
      const act = async action => assert.ok(await run.act(action, run.events.length))
      const events = (kind, alias = 'a') => run.events.filter(e => e.kind === kind && e.alias === alias)
      await act('approve')
      const key = run.key('a')
      if (timing === 'after') await act('read')
      await act(timing === 'during' ? 'race' : 'revoke')
      const [revoked] = events('revoked')
      assert.equal(revoked.workers.a.permission, 'Revoked')
      assert.equal(revoked.workers.a.reads, timing === 'before' ? 0 : 1)
      assert.equal(revoked.workers.a.releases, timing === 'after' ? 1 : 0)
      assert.equal(events('published').length, 0)
      if (timing === 'during') {
        const [blocked] = events('blockedRelease')
        assert.ok(events('lookup')[0].seq < revoked.seq && revoked.seq < blocked.seq)
        assert.equal(blocked.request, events('lookup')[0].request)
        assert.equal(blocked.workers.a.permission, 'Revoked')
      } else {
        if (timing === 'after') {
          const [withheld] = events('withheld')
          assert.ok(events('released')[0].seq < revoked.seq && revoked.seq < withheld.seq)
          assert.equal(withheld.request, events('released')[0].request)
        }
        await act('retry')
        assert.equal(events('denied')[0].reason, 'cancelled')
        assert.equal(run.workers.a.reads, revoked.workers.a.reads)
        assert.equal(events('published').length, 0)
        await act('renew')
        assert.notEqual(run.key('a'), key)
        if (timing === 'after') {
          const stale = await run.host.command('publish', { alias: 'a', key, claim: example === 'release',
            request: events('released')[0].request })
          assert.ok(stale.rejected)
        }
        await act('readAgain')
        assert.equal(events('published').length, 1)
        assert.equal(events('published')[0].request, events('released').at(-1).request)
      }
      assert.equal(events('published', 'b').length, 1)
      await act('finish')
      for (const alias of ['a', 'b']) {
        assert.equal(events('started', alias).length, 1)
        assert.equal(events('exited', alias).length, 1)
      }
    })
  }
}
