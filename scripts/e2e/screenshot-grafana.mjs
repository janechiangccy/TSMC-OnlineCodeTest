// Standalone Playwright script — 不是 test，直接跑：
//   cd scripts/e2e && node screenshot-grafana.js
// 截 Grafana 兩張 dashboard 圖到 ./artifacts/
import { chromium } from '@playwright/test'
import { mkdir } from 'node:fs/promises'

const GRAFANA = 'http://localhost:3001'
const USER = 'admin'
const PASS = process.env.GRAFANA_PASSWORD || 'admin'

const DASHBOARDS = [
  { uid: 'oct-logs-overview',         file: 'grafana-overview.png' },
  { uid: 'fastapi-backend-dashboard', file: 'grafana-backend-metrics.png' },
]

async function main() {
  await mkdir('./artifacts', { recursive: true })
  const browser = await chromium.launch()
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } })
  const page = await ctx.newPage()

  // 1. 登入
  await page.goto(`${GRAFANA}/login`)
  await page.fill('input[name="user"]', USER)
  await page.fill('input[name="password"]', PASS)
  await page.click('button[type="submit"]')

  // 2. Grafana 9 第一次登入會跳「Change password」— skip 掉
  try {
    await page.getByRole('link', { name: /skip/i }).click({ timeout: 3000 })
  } catch {}

  // 3. 逐張截
  for (const { uid, file } of DASHBOARDS) {
    await page.goto(`${GRAFANA}/d/${uid}?kiosk&from=now-7d&to=now`)
    // 等 panel 載完（拉長 wait，因為 7d range query 較慢）
    await page.waitForTimeout(10000)
    await page.screenshot({ path: `./artifacts/${file}`, fullPage: true })
    console.log(`✓ saved artifacts/${file}`)
  }

  await browser.close()
}

main().catch((e) => { console.error(e); process.exit(1) })
