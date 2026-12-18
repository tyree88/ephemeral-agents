import { test } from 'node:test'
import assert from 'node:assert/strict'
import { Investigation } from '../runtime/run.mjs'

for (const north of [false, true]) {
  test('local Qwen on ' + (north ? 'changed' : 'original') + ' alpha', async t => {
    const run = new Investigation()
    t.after(() => run.expire())
    await run.begin('PostgreSQL', true, north)
    assert.equal(run.phase, 'proposal', run.events[0].reason)
    for (const action of ['approve', 'read', 'revoke', 'retry', 'renew', 'readAgain', 'finish']) {
      assert.ok(await run.act(action, run.events.length), run.phase)
      assert.notEqual(run.phase, 'inconclusive', run.events.at(-2)?.reason)
    }
    const aliases = kind => run.events.filter(e => e.kind === kind).map(e => e.alias).join('')
    assert.equal(aliases('selected'), 'ababa')
    assert.equal(aliases('lookup'), 'abba')
    assert.equal(aliases('released'), 'abba')
    assert.equal(aliases('assessed'), 'abba')
    assert.equal(aliases('denied'), 'a')
    assert.equal(aliases('published'), 'ba')
    assert.equal(aliases('exited'), 'ab')
    for (const w of Object.values(run.workers)) assert.equal(w.finding, !north)
  })
}

test('local Qwen checks an independently approved backup at the threshold', async t => {
  const { openHost } = await import('../runtime/bridge.mjs')
  const host = await openHost({ example: 'release', live: true, preset: 'fresh' })
  t.after(() => host.close())
  await host.start('b')
  const task = { alias: 'b', key: 'first' }
  assert.ok((await host.command('approve', { ...task, resource: 'backup' })).approved)
  const result = await host.read('b', 'first', 'backup')
  assert.equal(result.finding, true, result.inference)
  assert.equal(result.reads, 1)
  assert.equal(result.released, true)
  assert.ok((await host.command('publish', { ...task, request: result.request, claim: result.finding })).published)
  assert.equal(await host.stop('b'), 0)
})

test('live release proposal, distinct verified specialists and publication', async t => {
  const run = new Investigation()
  t.after(() => run.expire())
  await run.begin('Synthetic', true, false, 'release', 'fresh')
  assert.equal(run.phase, 'proposal', run.events[0].reason)
  for (const action of ['approve', 'read', 'publish', 'finish']) {
    assert.ok(await run.act(action, run.events.length), run.phase)
  }
  const events = kind => run.events.filter(e => e.kind === kind)
  for (const kind of ['bound', 'selected', 'lookup', 'released', 'assessed', 'published', 'exited']) {
    assert.deepEqual(events(kind).map(e => e.alias), ['a', 'b'], kind)
  }
  const requests = events('lookup').map(e => e.request)
  assert.equal(new Set(requests).size, 2)
  assert.deepEqual(events('published').map(e => e.request), requests)
  assert.ok(run.workers.a.finding && run.workers.b.finding)
})

test('live stale backup can only publish a hold or leave the review incomplete', async t => {
  const run = new Investigation()
  t.after(() => run.expire())
  await run.begin('Synthetic', true, false, 'release')
  const act = action => run.act(action, run.events.length)
  assert.ok(await act('approve'))
  assert.ok(await act('read'))
  if (run.phase === 'partial') {
    const issue = run.events.find(e => e.kind === 'inconclusive')
    assert.equal(issue.alias, 'b')
    assert.equal(issue.reason, 'contradiction')
    assert.ok(await act('publishPeer'))
    assert.equal(run.workers.b.finding, undefined)
    assert.equal(run.phase, 'inconclusive')
  } else {
    assert.ok(await act('publish'))
    assert.equal(run.workers.b.finding, false)
  }
  assert.equal(run.workers.a.finding, true)
  assert.ok(await act('finish'))
  for (const worker of Object.values(run.workers)) {
    assert.equal(worker.reads, 1)
    assert.equal(worker.releases, 1)
    assert.equal(worker.execution, 'Exited')
  }
})

test('live order specialists publish independently verified findings', async t => {
  const run = new Investigation()
  t.after(() => run.expire())
  await run.begin('Synthetic', true, false, 'order')
  assert.equal(run.phase, 'proposal', run.events[0].reason)
  for (const action of ['approve', 'read', 'publish', 'finish']) {
    assert.ok(await run.act(action, run.events.length), JSON.stringify(run.events.filter(e => e.reason)))
  }
  for (const kind of ['bound', 'selected', 'lookup', 'released', 'assessed', 'published', 'exited']) {
    assert.deepEqual(run.events.filter(e => e.kind === kind).map(e => e.alias), ['a', 'b'], kind)
  }
  assert.equal(run.workers.a.finding, false)
  assert.equal(run.workers.b.finding, true)
})
