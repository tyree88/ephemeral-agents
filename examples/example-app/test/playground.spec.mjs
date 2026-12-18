import { test, expect } from '@playwright/test'

async function click(page, name) {
  await page.getByRole('button', { name, exact: true }).click()
  if (['Stop workers', 'End run', 'Deny request'].includes(name)) {
    // Both exit events can arrive before the host removes the Docker network.
    await expect(page.getByRole('button', { name: 'New investigation' })).toBeEnabled({ timeout: 15000 })
    await expect(page.locator('.log')).not.toContainText('Fixture cleanup unconfirmed')
  }
}

async function visibleMap(page) {
  const nodes = page.locator('.mapNode')
  await expect(nodes).toHaveCount(5)
  for (const node of await nodes.all()) {
    await expect(node).toBeVisible()
    await expect(node).toBeInViewport({ ratio: 0.95 })
  }
  const edges = page.locator('.react-flow__edge-path')
  await expect(edges).toHaveCount(5)
  for (const edge of await edges.all()) {
    await expect(edge).toHaveAttribute('d', /M\S+/)
  }
}

test('guided comparison stays visible across replay, resize and fresh approval', async ({ page }) => {
  await page.goto('/')
  await visibleMap(page)
  await click(page, 'Start investigation')
  await click(page, 'Approve both')
  await click(page, 'Run both checks')
  await click(page, 'Revoke Agent A')
  await expect(page.locator('.mapNode.a')).toContainText('Revoked')
  await page.reload()
  await expect(page.locator('.mapNode.a')).toContainText('Revoked')
  await visibleMap(page)
  await expect(page.getByText('Worker started', { exact: false })).toHaveCount(2)
  await page.locator('.mapNode.a').focus()
  await page.keyboard.press('Enter')
  for (const state of ['Running', 'Verified', 'Revoked']) {
    await expect(page.getByRole('dialog')).toContainText(state)
  }
  await page.keyboard.press('Escape')
  await click(page, 'Retry both checks')
  await expect(page.locator('.statbar')).toContainText('Reads 3')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.evaluate(() => window.scrollTo(0, 0))
  await visibleMap(page)
  await click(page, 'Reapprove A')
  await click(page, 'Run A again')
  await click(page, 'Stop workers')
  await expect(page.locator('.statbar')).toContainText('Running 0')
  await expect(page.locator('.statbar')).toContainText('Reads 4')
  await expect(page.locator('.statbar')).toContainText('Findings 2')
  await expect(page.locator('.mapNode.a')).toContainText('Exited')
  await expect(page.locator('.mapNode.b')).toContainText('Exited')
})

test('a denied proposal and a new run share no workers or event history', async ({ page }) => {
  await page.goto('/')
  await click(page, 'Start investigation')
  await click(page, 'Deny request')
  await expect(page.locator('.log')).toContainText('No workers started')
  await click(page, 'New investigation')
  await expect(page.locator('.log')).not.toContainText('No workers started')
  await click(page, 'Approve both')
  await click(page, 'Revoke A first')
  await click(page, 'Retry both checks')
  await click(page, 'End run')
  await expect(page.locator('.statbar')).toContainText('Reads 1')
})

test.describe('shared database', () => {
  test.skip(!process.env.PLAY_DB, 'Requires Docker')
  for (const race of [false, true]) {
    test(race ? 'cancel in SQL release gap' : 'compare actual SQL reads', async ({ page }) => {
      await page.goto('/')
      await page.getByLabel('Data source').selectOption('PostgreSQL')
      await click(page, 'Start investigation')
      await click(page, 'Approve both')
      if (race) {
        await click(page, 'Try revoking A during the lookup')
        await expect(page.locator('.log')).toContainText('Region withheld from worker')
        await expect(page.locator('.worker').first()).toContainText('Revoked')
      } else {
        await click(page, 'Run both checks')
        await click(page, 'Revoke Agent A')
        await click(page, 'Retry both checks')
        await click(page, 'Reapprove A')
        await click(page, 'Run A again')
      }
      await click(page, 'Stop workers')
      await expect(page.locator('.log')).toContainText('Worker exited')
      await expect(page.locator('.statbar')).toContainText('Running 0')
      await expect(page.locator('.statbar')).toContainText('Reads ' + (race ? 2 : 4))
      await expect(page.locator('.statbar')).toContainText('Findings ' + (race ? 1 : 2))
      const trace = (await page.locator('pre').allTextContents()).map(line => JSON.parse(line)).reverse()
      const lookups = trace.filter(e => e.kind === 'lookup')
      expect(lookups.map(e => e.alias)).toEqual(race ? ['a','b'] : ['a','b','b','a'])
      expect(new Set(lookups.map(e => e.request)).size).toBe(lookups.length)
      expect(trace.filter(e => e.kind === 'exited')).toHaveLength(2)
      expect(trace.filter(e => e.kind === 'started')).toHaveLength(2)
      expect(JSON.stringify(trace)).not.toMatch(/sentinel|private-a|handle|password|prompt/)
    })
  }
})

for (const [index, scenario] of ['expiry', 'outage', 'shutdown'].entries()) {
  test('render ' + scenario + ' honestly', async ({ page }) => {
    await page.goto('http://127.0.0.1:' + (3112 + index))
    if (process.env.PLAY_DB) await page.getByLabel('Data source').selectOption('PostgreSQL')
    await click(page, 'Start investigation')
    await click(page, 'Approve both')
    await click(page, 'Run both checks')
    if (scenario === 'outage') {
      await expect(page.locator('.guide')).toContainText('Access could not be verified')
      await expect(page.locator('.statbar')).toContainText('Reads 0')
    } else {
      await click(page, 'Publish both')
      if (scenario === 'expiry') {
        await expect(page.locator('.mapNode.a')).toContainText('Expired')
        await expect(page.locator('.statbar')).toContainText('Findings 0')
      }
    }
    await click(page, 'Stop workers')
    await expect(page.locator('.mapNode.a')).toContainText(scenario === 'shutdown' ? 'Unknown' : 'Exited')
    await expect(page.locator('.mapNode.b')).toContainText('Exited')
  })
}

test('lost connection never replays an owner decision', async ({ page, context }) => {
  await page.goto('/')
  await click(page, 'Start investigation')
  await click(page, 'Approve both')
  await expect(page.locator('.mapNode.a')).toContainText('Active')
  await context.setOffline(true)
  try {
    await expect(page.locator('.guide [role=alert]')).toContainText('Connection interrupted')
    // The connection may drop between A's registration and B's startup.
    await expect(page.locator('.guide .primary')).toBeDisabled()
  } finally {
    await context.setOffline(false)
  }
  await expect(page.getByText('Run both checks')).toBeEnabled({ timeout: 10000 })
  await expect(page.getByText('Worker started', { exact: false })).toHaveCount(2)
  await click(page, 'Revoke A first')
  await click(page, 'Retry both checks')
  await click(page, 'End run')
  await expect(page.locator('.statbar')).toContainText('Reads 1')
})

for (const variant of ['Qwen', 'QwenChanged']) {
  test('live browser run with ' + variant, async ({ page }) => {
    test.skip(!process.env.PLAY_LIVE, 'Requires Docker and pinned local Qwen')
    test.setTimeout(100000)
    await page.goto('/')
    await click(page, 'Live Qwen')
    await page.getByLabel('Test data').selectOption(variant)
    await click(page, 'Start investigation')
    await click(page, 'Approve both')
    for (const name of ['Run both checks', 'Revoke Agent A', 'Retry both checks', 'Reapprove A', 'Run A again']) {
      await click(page, name)
    }
    const label = variant === 'Qwen' ? 'Matches east' : 'Outside east'
    await expect(page.locator('.worker').first()).toContainText(label)
    await expect(page.locator('.worker').last()).toContainText(label)
    await click(page, 'Stop workers')
    await expect(page.locator('.mapNode.b')).toContainText('Exited')
    const trace = (await page.locator('pre').allTextContents()).map(line => JSON.parse(line)).reverse()
    const ids = kind => trace.filter(e => e.kind === kind).map(e => e.request)
    expect(ids('selected')).toHaveLength(5)
    expect(ids('denied')).toHaveLength(1)
    expect(ids('lookup')).toHaveLength(4)
    expect(ids('released')).toEqual(ids('lookup'))
    expect(ids('assessed')).toEqual(ids('released'))
    expect(ids('published')).toEqual(ids('lookup').slice(-2))
    expect(trace.every(e => e.mode === 'Qwen' && e.provider === 'PostgreSQL')).toBe(true)
    expect(JSON.stringify(trace)).not.toMatch(/private-a|handle|prompt|password|gguf|127.0.0.1/)
  })
}

test('guided specialists retain their scope across refresh and change jobs only on a new run', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('combobox', { name: 'Example', exact: true }).selectOption('release')
  await click(page, 'Start investigation')
  await click(page, 'Approve both')
  await click(page, 'Run both checks')
  await click(page, 'Revoke Agent A')
  await page.reload()
  await expect(page.locator('h1')).toHaveText('Release readiness')
  await click(page, 'Retry both checks')
  await expect(page.locator('.log')).toContainText('access revoked')
  await expect(page.locator('.outcome')).toHaveCount(0)
  await expect(page.locator('.worker').last()).toContainText('Backup stale')
  await expect(page.locator('.worker').first()).not.toContainText('Build passed')
  await click(page, 'Reapprove A')
  await click(page, 'Run A again')
  await expect(page.locator('.outcome')).toContainText('over 24 hours')
  await expect(page.locator('.worker').first()).toContainText('Build passed')
  await click(page, 'Stop workers')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByLabel('Next example').selectOption('order')
  await click(page, 'New investigation')
  await click(page, 'Approve both')
  await page.locator('.worker').first().click()
  await expect(page.getByRole('dialog')).toContainText('metadata.read / stock')
  await expect(page.getByRole('dialog')).toContainText('Reads · worker lifetime')
  await page.keyboard.press('Escape')
  await click(page, 'Run both checks')
  await click(page, 'Publish both')
  await expect(page.locator('.outcome')).toContainText('cannot ship today')
  await expect(page.locator('.worker').first()).toContainText('Low stock')
  await expect(page.locator('.worker').last()).toContainText('Slot open')
  await expect(page.locator('.log')).not.toContainText('"example": "release"')
  await click(page, 'Stop workers')
  await expect(page.locator('.statbar')).toContainText('Running 0')
  await expect(page.locator('.outcome')).toContainText('Fewer than 3')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('phone users can start an order from the first screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('combobox', { name: 'Example' }).selectOption('order')
  await expect(page.locator('h1')).toHaveText('Order fulfillment')
  await page.evaluate(() => window.scrollTo(0, 0))
  await expect(page.getByRole('button', { name: 'Start investigation' })).toBeInViewport({ ratio: 1 })
})

for (const example of ['order', 'release']) test(example + ' replay shows revocation before withholding and preserves an incomplete review', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('combobox', { name: 'Example' }).selectOption(example)
  await click(page, 'Start investigation')
  await click(page, 'Approve both')
  await click(page, 'Try revoking A during the lookup')
  await click(page, 'Stop workers')
  await page.reload()
  await expect(page.locator('.log')).toContainText('Status withheld from worker')
  const trace = (await page.locator('pre').allTextContents()).map(line => JSON.parse(line)).reverse()
  const revoked = trace.find(e => e.kind === 'revoked')
  const blocked = trace.find(e => e.kind === 'blockedRelease')
  expect(revoked.seq).toBeLessThan(blocked.seq)
  expect(blocked.workers.a).toMatchObject({ permission: 'Revoked', reads: 1, releases: 0 })
  await expect(page.locator('.guide')).toContainText('A received no data')
  await expect(page.locator('.outcome')).toHaveCount(0)
  await expect(page.getByLabel('Next example')).toHaveValue(example)
})

for (const [index, variant] of ['hold', 'contradiction', 'missing_weights', 'live'].entries()) {
  test('release review with ' + variant, async ({ page }) => {
    test.skip(variant === 'live' && !process.env.PLAY_LIVE, 'Needs local Qwen')
    test.setTimeout(90000)
    if (variant === 'contradiction') await page.setViewportSize({ width: 390, height: 844 })
    await page.goto(variant === 'live' ? '/' : 'http://127.0.0.1:' + (3115 + index))
    await page.getByRole('combobox', { name: 'Example' }).selectOption('release')
    await click(page, 'Live Qwen')
    await expect(page.locator('h1')).toHaveText('Release readiness')
    if (variant === 'live') await page.getByLabel('Test data').selectOption('fresh')
    await click(page, 'Start investigation')
    if (variant === 'missing_weights') {
      await expect(page.getByRole('status').filter({ hasText: 'local Qwen file is missing' })).toBeVisible()
      await click(page, 'End run')
      await expect(page.locator('.statbar')).toContainText('Reads 0')
      return
    }
    await click(page, 'Approve both')
    await click(page, 'Run both checks')
    await expect(page.locator('.statbar')).toContainText('Reads 2', { timeout: 60000 })
    await page.reload()
    await expect(page.locator('h1')).toHaveText('Release readiness')
    if (variant === 'contradiction') {
      await expect(page.locator('.guide')).toContainText('conflicted with the authorized evidence')
      await click(page, 'Publish verified finding')
      await expect(page.locator('.guide')).toContainText('Review inconclusive')
      await expect(page.locator('.outcome')).toHaveCount(0)
      await expect(page.locator('.worker').first()).toContainText('Build passed')
      await click(page, 'End run')
    } else {
      await click(page, 'Publish both')
      await expect(page.locator('.outcome')).toContainText(variant === 'hold' ? 'Hold the release' : 'Both release checks passed')
      await click(page, 'Stop workers')
    }
    const trace = (await page.locator('pre').allTextContents()).map(line => JSON.parse(line)).reverse()
    const requests = kind => trace.filter(e => e.kind === kind).map(e => e.request)
    const reads = requests('lookup')
    expect(reads).toHaveLength(2)
    expect(new Set(reads).size).toBe(2)
    expect(requests('selected')).toEqual(reads)
    expect(requests('released')).toEqual(reads)
    expect(requests('assessed')).toEqual(variant === 'contradiction' ? reads.slice(0, 1) : reads)
    expect(requests('published')).toEqual(requests('assessed'))
    expect(requests('exited')).toHaveLength(2)
    expect(JSON.stringify(trace)).not.toMatch(/handle|prompt|password|gguf|"status":|127.0.0.1/)
  })
}

test('live 32-hour review never presents a stale backup as fresh', async ({ page }) => {
  test.skip(!process.env.PLAY_LIVE, 'Needs local Qwen')
  test.setTimeout(90000)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await click(page, 'Live Qwen')
  await page.getByRole('combobox', { name: 'Example' }).selectOption('release')
  await click(page, 'Start investigation')
  await click(page, 'Approve both')
  await click(page, 'Run both checks')
  const publish = page.getByRole('button', { name: /^Publish (both|verified finding)$/ })
  await expect(publish).toBeEnabled({ timeout: 60000 })
  const partial = await publish.innerText() === 'Publish verified finding'
  await publish.click()
  console.log(partial ? '32h inconclusive — checking withheld contradiction' : '32h checking verified hold')
  if (partial) {
    await expect(page.locator('.guide')).toContainText('conflicted with the authorized evidence')
    await expect(page.locator('.outcome')).toHaveCount(0)
    await click(page, 'End run')
  } else {
    await expect(page.locator('.outcome')).toContainText('Hold the release')
    await click(page, 'Stop workers')
  }
  await expect(page.locator('.worker').first()).toContainText('Build passed')
  await expect(page.locator('.statbar')).toContainText('Reads 2')
  await expect(page.locator('.statbar')).toContainText(partial ? 'Findings 1' : 'Findings 2')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('live order verifies the two independent specialists', async ({ page }) => {
  test.skip(!process.env.PLAY_LIVE, 'Needs local Qwen')
  test.setTimeout(90000)
  await page.goto('/')
  await page.getByRole('combobox', { name: 'Example', exact: true }).selectOption('order')
  for (const action of ['Live Qwen', 'Start investigation', 'Approve both', 'Run both checks', 'Publish both']) {
    await click(page, action)
  }
  await expect(page.locator('.outcome')).toContainText('Fewer than 3 units')
  await click(page, 'Stop workers')
  const events = (await page.locator('pre').allTextContents()).map(JSON.parse).reverse()
  for (const kind of ['selected', 'lookup', 'released', 'assessed', 'published', 'exited']) {
    expect(events.filter(e => e.kind === kind).map(e => e.alias)).toEqual(['a', 'b'])
  }
})

for (const live of [false, true]) {
  for (const [example, preset, expected] of [
    ['release', 'fresh', 'Both release checks passed'],
    ['release', 'late', 'over 24 hours'],
    ['release', 'failed', 'build failed'],
    ['order', 'standard', 'Fewer than 3 units'],
    ['order', 'two', 'This order can ship'],
    ['order', 'closed', 'No pickup slots'],
  ]) {
    test((live ? 'Qwen' : 'Guided') + ' preset ' + preset, async ({ page }) => {
      test.skip(live && !process.env.PLAY_LIVE, 'Needs local Qwen')
      test.setTimeout(90000)
      await page.goto('/')
      await page.getByRole('combobox', { name: 'Example' }).selectOption(example)
      if (live) await click(page, 'Live Qwen')
      await page.getByLabel('Test data').selectOption(preset)
      await click(page, 'Start investigation')
      await expect(page.getByRole('button', { name: 'Approve both' })).toBeEnabled({ timeout: 30000 })
      await page.reload()
      await expect(page.locator('.guide')).toContainText(example === 'release' ? '24 hours' :
        (preset === 'standard' ? '3 units' : '2 units'))
      await click(page, 'Approve both')
      await click(page, 'Run both checks')
      await expect(page.locator('.statbar')).toContainText('Reads 2', { timeout: 30000 })
      await expect(page.getByRole('button', { name: /^Publish|^End run/ }).first()).toBeEnabled()
      if (live && await page.getByRole('status').filter({ hasText: 'conflicted' }).count()) {
        console.log(preset, 'inconclusive — contradiction withheld')
        await expect(page.locator('.outcome')).toHaveCount(0)
        if (await page.getByRole('button', { name: 'Publish verified finding' }).count()) await click(page, 'Publish verified finding')
        await click(page, 'End run')
      } else {
        await click(page, 'Publish both')
        await expect(page.locator('.outcome')).toContainText(expected)
        await click(page, 'Stop workers')
      }
    })
  }
}

test('SQLite receipt survives host replacement without granting reads or publication', async ({ page, browser }) => {
  const logs = []
  page.on('console', message => logs.push(message.text()))
  await page.goto('/')
  await page.getByRole('link', { name: 'Explore SQLite recovery' }).click()
  async function step(name, reads, published) {
    const reply = page.waitForResponse(response => response.url().endsWith('/play/recovery') &&
      response.request().postDataJSON().action !== 'status')
    await click(page, name)
    const body = await (await reply).json()
    const row = body.rows.at(-1)
    expect(Object.keys(row).sort()).toEqual(body.rows.length === 1
      ? ['action', 'published', 'reads', 'reference'] : ['action', 'published', 'reads'])
    expect(row.reads).toBe(reads)
    expect(row.published).toBe(published)
    await expect(page.locator('tbody tr')).toHaveCount(body.rows.length)
    await expect(page.locator('.ledger')).toContainText('No active access')
    logs.push(JSON.stringify(body), await page.locator('main').innerText())
  }
  await step('Approve one read and revoke', 1, false)
  const receipt = await page.locator('code').innerText()
  expect(receipt).toMatch(/^[a-f0-9]{24}$/)
  await page.reload()
  await expect(page.locator('code')).toHaveText(receipt)
  await expect(page.locator('tbody tr')).toHaveCount(1)
  const other = await browser.newPage()
  try {
    await other.goto(new URL('/recovery', page.url()).href)
    await expect(other.getByRole('button', { name: 'Approve one read and revoke' })).toBeEnabled()
    await expect(other.locator('tbody tr')).toHaveCount(0)
    await expect(other.locator('main')).not.toContainText(receipt)
  } finally { await other.close() }
  await step('Restart and retry', 0, false)
  await page.setViewportSize({ width: 375, height: 812 })
  await step('Test conflicting history', 0, false)
  expect(/east/i.test(logs.join(' '))).toBe(false)
  await step('Approve a new read and publish', 1, true)
  await expect(page.getByText(/region matches East/)).toBeVisible()
  expect(await page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
  expect(/handle|key_hash|request_id|unknown_assignment|authority_unavailable|snapshot|generation|evidence|[a-f0-9]{32}/i.test(logs.join(' '))).toBe(false)
})
