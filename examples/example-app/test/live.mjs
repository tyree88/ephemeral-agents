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
