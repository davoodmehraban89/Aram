import { expect, test } from '@playwright/test'
import { loginAsAdmin } from './helpers'

// The full workflow runs against the live FastAPI backend proxied at /api.
// It is skipped when the backend is not reachable so the frontend-only CI job
// stays green; set ARAM_E2E_BACKEND=1 (with the backend running) to enable it.
const backendEnabled = process.env.ARAM_E2E_BACKEND === '1'

test.describe('full workbench workflow', () => {
  test.skip(!backendEnabled, 'requires the backend (ARAM_E2E_BACKEND=1)')

  test('company -> ledger -> mapping -> statement -> drill-down -> approval', async ({ page }) => {
    // Real 1404 ledger: ~131k rows imported, then statements built. Minutes, not seconds.
    test.setTimeout(600_000)

    // 0. Real session first (R1): nothing below is reachable without it.
    await loginAsAdmin(page)

    // 1. Company + fiscal year (capture the year id from the real response)
    await page.getByLabel('کد شرکت').fill('E2E')
    await page.getByLabel('نام شرکت').fill('شرکت آزمون')
    await page.getByLabel('سال مالی').fill('1404')
    const [created] = await Promise.all([
      page.waitForResponse(
        (r) => r.url().includes('/api/v1/companies') && r.request().method() === 'POST',
      ),
      page.getByRole('button', { name: 'ایجاد' }).click(),
    ])
    const { year_id: yearId } = (await created.json()) as { year_id: number }
    await expect(page.getByText('بارگذاری دفتر کل')).toBeVisible()

    // 2. Ledger import (real source workbook)
    const ledger = page.locator('input[type="file"]').first()
    await ledger.setInputFiles('../data/source_ledgers/source_1404.xlsx')
    await page.getByRole('button', { name: 'درون‌ریزی', exact: true }).click()
    await expect(page.getByText(/درون‌ریزی شد/)).toBeVisible({ timeout: 300_000 })

    // 2b. Map one real account, so the build produces a line to drill into.
    // Without a mapping every account is unmapped and the statements have no
    // lines — the drill-down step below would have nothing to click.
    const token = await page.evaluate(() => sessionStorage.getItem('aram.token'))
    const headers = { Authorization: `Bearer ${token}` }
    const queue = await (
      await page.request.get(`/api/v1/years/${yearId}/unknown-accounts`, { headers })
    ).json()
    expect(queue.count).toBeGreaterThan(0)
    const note = await (
      await page.request.post(`/api/v1/years/${yearId}/notes`, {
        headers,
        data: { note_number: '99', title: 'یادداشت آزمون', statement: 'BS', section: 'Assets' },
      })
    ).json()
    const mapped = await page.request.post(`/api/v1/years/${yearId}/mappings`, {
      headers,
      data: { account_code: queue.accounts[0].account_full_code, target_note_id: note.note_id },
    })
    expect(mapped.status()).toBe(200)

    // 3. Build statements
    await page.getByRole('button', { name: 'ساخت صورت‌های مالی' }).click()
    await expect(page.getByRole('button', { name: 'مشاهدهٔ منبع' }).first()).toBeVisible({
      timeout: 120_000,
    })

    // 4. Drill-down to a source row
    await page.getByRole('button', { name: 'مشاهدهٔ منبع' }).first().click()
    await expect(page.getByText('ریشه‌یابی:')).toBeVisible()

    // 5. Controls + approval gate
    await page.getByRole('button', { name: 'اجرای کنترل‌ها' }).click()
    await expect(page.getByText(/کنترل‌های حیاتی/)).toBeVisible()
  })
})
