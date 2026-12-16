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
