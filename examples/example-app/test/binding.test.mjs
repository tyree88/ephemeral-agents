import { test } from 'node:test'
import assert from 'node:assert/strict'
import { openHost } from '../runtime/bridge.mjs'

test('binding, scope and delivery survive a peer presenting the wrong assignment', async t => {
  const host = await openHost()
  t.after(() => host.close())
  const a = await host.start('a')
  const b = await host.start('b')
  assert.notEqual(a, b)
  const review = { alias: 'a', key: 'first', resource: 'alpha' }
  assert.deepEqual(await host.command('approve', { ...review, alias: 'c' }), { rejected: true })
  assert.ok((await host.command('approve', review)).approved)
  const wrong = await host.read('a', 'first', 'beta')
  assert.equal(wrong.reads, 0)
  assert.equal(wrong.reason, 'outside_assignment')
  const allowed = await host.read('a', 'first', 'alpha')
  assert.equal(allowed.reads, 1)
  const copied = await host.read('b', 'first', 'alpha')
  assert.equal(copied.reads, 0)
  assert.equal(copied.reason, 'wrong_worker')
  const publish = alias => host.command('publish', { alias, key: 'first', claim: allowed.matchesEast, request: allowed.request })
  assert.ok((await publish('b')).rejected)
  assert.ok((await publish('a')).published)
  assert.ok((await publish('a')).rejected)
})

test('retirement reserves the alias and replacement needs fresh approval', async t => {
  const host = await openHost()
  t.after(() => host.close())
  await host.start('a')
  const review = { alias: 'a', key: 'first', resource: 'alpha' }
  await host.command('approve', review)
  assert.equal(await host.stop('a'), 0)
  await assert.rejects(host.start('a'), /Alias already used/)
  assert.ok((await host.command('approve', review)).rejected)
  await host.start('c')
  assert.equal((await host.read('c', 'first', 'alpha')).reads, 0)
  assert.ok((await host.command('approve', { ...review, alias: 'c', key: 'fresh' })).approved)
  assert.equal((await host.read('c', 'fresh', 'alpha')).reads, 1)
})

test('each specialist has its own scope and the host checks the finding', async t => {
  const host = await openHost({ example: 'release' })
  t.after(() => host.close())
  await host.start('b')
  const approval = resource => host.command('approve', { alias: 'b', key: 'review', resource })
  for (const other of ['build', 'stock', 'alpha']) assert.ok((await approval(other)).rejected)
  assert.ok((await approval('backup')).approved)
  assert.equal((await host.read('b', 'review', 'build')).reads, 0)
  const result = await host.read('b', 'review', 'backup')
  assert.equal(result.finding, false)
  assert.ok((await host.command('publish', {
    alias: 'b', key: 'review', request: result.request, claim: true,
  })).rejected)
})

test('order rejects swapped resources and evidence from a release', async t => {
  const prior = await openHost({ example: 'release' })
  t.after(() => prior.close())
  await prior.start('a')
  await prior.command('approve', { alias: 'a', key: 'one', resource: 'build' })
  const build = await prior.read('a', 'one', 'build')
  const host = await openHost({ example: 'order' })
  t.after(() => host.close())
  await host.start('a')
  const task = { alias: 'a', key: 'one' }
  assert.equal((await host.read('a', 'one', 'stock')).reads, 0)
  assert.ok((await host.command('approve', { ...task, resource: 'stock' })).approved)
  assert.equal((await host.read('a', 'one', 'pickup')).reads, 0)
  const stock = await host.read('a', 'one', 'stock')
  assert.equal(stock.finding, false)
  assert.ok((await host.command('publish', { ...task, request: build.request, claim: stock.finding })).rejected)
})
