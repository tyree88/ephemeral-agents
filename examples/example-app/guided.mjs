import { discover } from './runtime/agent.mjs'
import { openHost } from './runtime/bridge.mjs'
import assert from 'node:assert/strict'

const [resource] = discover([{ resource: 'alpha', status: 'unknown' }])
console.log('Guided discovery proposes a region review for', resource)
const host = await openHost()
const review = { alias: 'a', key: 'review-1' }
try {
  await host.start(review.alias)
  const denied = await host.read(review.alias, review.key, resource)
  assert.ok(denied.denied && denied.reads === 0)
  console.log('Before approval · denied · 0 reads')
  assert.ok((await host.command('approve', { ...review, resource })).approved)
  const result = await host.read(review.alias, review.key, resource)
  assert.ok(result.released && result.reads === 1)
  const delivery = await host.command('publish', { ...review, claim: result.matchesEast, request: result.request })
  assert.ok(delivery.published)
  console.log('Same worker after approval · 1 synthetic read · matches east:', result.matchesEast)
  assert.equal(await host.stop(review.alias), 0)
  console.log('Worker exited')
} finally {
  await host.close()
}
