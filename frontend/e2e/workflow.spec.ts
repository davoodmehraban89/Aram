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

    // 1. Company + fiscal year
    await page.getByLabel('کد شرکت').fill('E2E')
    await page.getByLabel('نام شرکت').fill('شرکت آزمون')
    await page.getByLabel('سال مالی').fill('1404')
    await page.getByRole('button', { name: 'ایجاد' }).click()
    await expect(page.getByText('بارگذاری دفتر کل')).toBeVisible()

    // 2. Ledger import (real source workbook)
    const ledger = page.locator('input[type="file"]').first()
    await ledger.setInputFiles('../data/source_ledgers/source_1404.xlsx')
    await page.getByRole('button', { name: 'درون‌ریزی', exact: true }).click()
    await expect(page.getByText(/درون‌ریزی شد/)).toBeVisible({ timeout: 120000 })

    // 3. Build statements
    await page.getByRole('button', { name: 'ساخت صورت‌های مالی' }).click()
    await expect(page.getByRole('button', { name: 'مشاهدهٔ منبع' }).first()).toBeVisible({
      timeout: 60000,
    })

    // 4. Drill-down to a source row
    await page.getByRole('button', { name: 'مشاهدهٔ منبع' }).first().click()
    await expect(page.getByText('ریشه‌یابی:')).toBeVisible()

    // 5. Controls + approval gate
    await page.getByRole('button', { name: 'اجرای کنترل‌ها' }).click()
    await expect(page.getByText(/کنترل‌های حیاتی/)).toBeVisible()
  })
})
