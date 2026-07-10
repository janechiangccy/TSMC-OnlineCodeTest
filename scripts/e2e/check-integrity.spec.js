// Smoke check for integrity monitor (PR #64): blur / visibilitychange / large-paste
// triggers violation modal + POSTs /violation to backend.
import { test, expect } from '@playwright/test'

const USER = { username: 'demo_candidate', password: 'password123' }

async function enter(page) {
  await page.goto('/login')
  await page.locator('#username').fill(USER.username)
  await page.locator('#password').fill(USER.password)
  await page.getByRole('button', { name: '登入' }).click()
  await page.waitForURL('**/candidate/exams')
  const card = page.locator('div.border.rounded-lg').filter({ hasText: 'E2E 進行中考試' })
  await card.getByRole('button', { name: '開始作答' }).click()
  await page.getByRole('button', { name: '確認開始' }).click()
  await page.waitForURL('**/candidate/exams/*/take')
  await expect(page.getByRole('combobox')).toBeVisible({ timeout: 10_000 })
}

test('integrity monitor: blur triggers TAB_SWITCH violation modal + POST /violation', async ({ page }) => {
  await enter(page)
  const reqPromise = page.waitForRequest(r => r.url().includes('/violation') && r.method() === 'POST')
  // simulate blur (real Alt+Tab would set hasFocus → false; jsdom-ish env stays true so we mock it)
  await page.evaluate(() => {
    Object.defineProperty(document, 'hasFocus', { configurable: true, value: () => false })
    window.dispatchEvent(new Event('blur'))
  })
  await expect(page.getByText(/異常視窗切換/)).toBeVisible({ timeout: 5_000 })
  const req = await reqPromise
  const body = req.postDataJSON()
  expect(body.violation_type).toBe('TAB_SWITCH')
})

test('integrity monitor: large paste (>5 lines) triggers LARGE_PASTE violation', async ({ page }) => {
  await enter(page)
  const reqPromise = page.waitForRequest(r => r.url().includes('/violation') && r.method() === 'POST')
  // simulate paste of 6 lines into document
  await page.evaluate(() => {
    const dt = new DataTransfer()
    dt.setData('text', 'a\nb\nc\nd\ne\nf')
    document.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }))
  })
  await expect(page.getByText(/大量黏貼|大量複製/)).toBeVisible({ timeout: 5_000 })
  const req = await reqPromise
  expect(req.postDataJSON().violation_type).toBe('LARGE_PASTE')
})
