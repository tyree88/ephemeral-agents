import { test, expect } from '@playwright/test'

async function click(page, name) {
  await page.getByRole('button', { name, exact: true }).click()
}

async function visibleMap(page) {
  const nodes = page.locator('.mapNode')
  await expect(nodes).toHaveCount(5)
  for (const node of await nodes.all()) {
    await expect(node).toBeVisible()
    await expect(node).toBeInViewport({ ratio: 0.95 })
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
