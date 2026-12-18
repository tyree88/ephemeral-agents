import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:net'
import { once } from 'node:events'
import { mkdtemp, rm } from 'node:fs/promises'
import { createInterface } from 'node:readline'
import { discover, registerRegionTool, turn } from '../runtime/agent.mjs'
import { startWorker } from '../runtime/supervisor.mjs'

test('list-only discovery and a replaceable region tool', async () => {
  const inventory = [{ resource: 'alpha', status: 'unknown' }, { resource: 'beta', status: 'verified' }]
  assert.deepEqual(discover(inventory), ['alpha'])
  const tool = registerRegionTool(async () => ({ region: 'west' }))
  assert.deepEqual(await turn(tool, { resource: 'alpha' }), { matchesEast: false })
  await assert.rejects(turn(tool, { resource: 'alpha', owner: true }))
  await assert.rejects(turn(tool, { resource: 'alpha', sql: 'unsupported' }))
})

test('one application worker continues after denial through a local test endpoint', async t => {
  const path = await mkdtemp('/tmp/ea-')
  t.after(() => rm(path, { recursive: true, force: true }))
  const requests = []
  const endpoint = createServer(socket => {
    createInterface({ input: socket }).on('line', line => {
      requests.push(JSON.parse(line))
      const reply = requests.length === 1 ? { denied: true } : { region: 'east' }
      socket.write(JSON.stringify(reply) + '\n')
    })
  })
  endpoint.listen(path + '/tool')
  await once(endpoint, 'listening')
  t.after(() => endpoint.close())
  const worker = await startWorker(path + '/tool')
  t.after(() => worker.stop())
  const selection = { resource: 'alpha' }
  assert.deepEqual(await worker.turn(selection), { denied: true })
  assert.deepEqual(await worker.turn(selection), { matchesEast: true })
  assert.deepEqual(requests, [selection, selection])
  assert.deepEqual(await worker.stop(), [0, null])
})

test('status checks respond to changed data on either side of each threshold', async () => {
  const { checkStatus } = await import('../runtime/agent.mjs')
  for (const [resource, yes, no] of [
    ['build', 'passed', 'failed'], ['backup', 24, 25], ['stock', 3, 2], ['pickup', 1, 0],
  ]) {
    const check = status => checkStatus(async () => ({ status }), { resource })
    assert.deepEqual(await check(yes), { finding: true })
    assert.deepEqual(await check(no), { finding: false })
    if (resource === 'stock') assert.deepEqual(await check(4), { finding: true })
    await assert.rejects(check(null))
  }
})
