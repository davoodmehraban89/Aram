import { execFileSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import { loginAsAdmin } from './helpers'

// The full workflow runs against the live FastAPI backend proxied at /api.
// It is skipped when the backend is not reachable so the frontend-only CI job
// stays green; set ARAM_E2E_BACKEND=1 (with the backend running) to enable it.
const backendEnabled = process.env.ARAM_E2E_BACKEND === '1'

test.describe('full workbench workflow', () => {
  test.skip(!backendEnabled, 'requires the backend (ARAM_E2E_BACKEND=1)')

  test('company -> ledger -> mapping -> statement -> drill-down -> approval', async ({ page }) => {
    // Fresh-user flow uses the synthetic sample downloaded from this app.
    test.setTimeout(600_000)

    // 0. Real session first (R1): nothing below is reachable without it.
    await loginAsAdmin(page)

    // 1. Company + fiscal year (capture the year id from the real response)
    await page.getByLabel('کد شرکت').fill(`E2E-${Date.now()}`)
    await page.getByLabel('نام شرکت').fill('شرکت آزمون')
    await page.getByLabel('سال مالی').fill('1403')
    const [created] = await Promise.all([
      page.waitForResponse(
        (r) => r.url().includes('/api/v1/companies') && r.request().method() === 'POST',
      ),
      page.getByRole('button', { name: 'ایجاد' }).click(),
    ])
    const { year_id: yearId } = (await created.json()) as { year_id: number }
    await expect(page.getByText('بارگذاری دفتر کل')).toBeVisible()
    await expect(page.getByLabel('باز کردن دورهٔ ذخیره‌شده').locator(`option[value="${yearId}"]`)).toHaveText('شرکت آزمون — 1403')

    // 2. Download and preview the app-provided synthetic sample before strict import.
    const [sample] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button', { name: 'دانلود نمونهٔ مصنوعی دفتر', exact: true }).click(),
    ])
    expect(sample.suggestedFilename()).toBe('aram-ledger-synthetic.xlsx')
    const samplePath = await sample.path()
    expect(samplePath).not.toBeNull()
    await page.getByLabel('فایل دفتر کل', { exact: true }).setInputFiles({
      name: sample.suggestedFilename(),
      mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      buffer: await readFile(samplePath!),
    })
    await page.getByRole('button', { name: 'پیش‌نمایش دفتر', exact: true }).click()
    await expect(page.getByText(/آمادهٔ ثبت/)).toBeVisible()
    await page.getByRole('button', { name: 'درون‌ریزی', exact: true }).click()
    await expect(page.getByText(/درون‌ریزی شد/)).toBeVisible({ timeout: 300_000 })

    // 2b. Map one imported synthetic account so the build has a drilldown line.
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

    // Actual print Excel bytes must download as XLSX and reopen as a workbook.
    // This is format/parse evidence, not a claim of Microsoft Excel visual acceptance.
    const [printed] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button', { name: 'خروجی چاپی اکسل', exact: true }).click(),
    ])
    expect(printed.suggestedFilename()).toBe(`statements-${yearId}.xlsx`)
    const printedPath = await printed.path()
    expect(printedPath).not.toBeNull()
    const inspection = execFileSync(process.env.ARAM_E2E_PYTHON ?? 'python', ['-c',
      'import sys; from io import BytesIO; from pathlib import Path; from openpyxl import load_workbook; w=load_workbook(BytesIO(Path(sys.argv[1]).read_bytes()),read_only=True,data_only=False); assert w.sheetnames; assert any(s.max_row > 1 for s in w); w.close(); print("XLSX_REOPEN_PASS")',
      printedPath!,
    ], { encoding: 'utf8' })
    expect(inspection.trim()).toBe('XLSX_REOPEN_PASS')

    // 5. Controls + approval gate
    await page.getByRole('button', { name: 'اجرای کنترل‌ها' }).click()
    await expect(page.getByText(/کنترل‌های حیاتی/)).toBeVisible()
  })

  test('1404 mapping and exact ledger import through normal UI, then reopen saved period', async ({ page }) => {
    test.setTimeout(180_000)
    await loginAsAdmin(page)
    const companyCode = 'E2E-SOURCE-' + Date.now()
    const companyName = 'Synthetic source E2E'
    await page.getByLabel('کد شرکت').fill(companyCode)
    await page.getByLabel('نام شرکت').fill(companyName)
    await page.getByLabel('سال مالی').fill('1404')
    const [created] = await Promise.all([
      page.waitForResponse(r => r.url().endsWith('/api/v1/companies') && r.request().method() === 'POST'),
      page.getByRole('button', { name: 'ایجاد', exact: true }).click(),
    ])
    const { year_id: yearId } = await created.json() as { year_id: number }
    // Generate both synthetic workbooks using the test-only Python builders.
    const raw = execFileSync(process.env.ARAM_E2E_PYTHON ?? 'python', [
      '-c',
      'import sys,json,base64; sys.path.insert(0,"../backend/tests"); from test_ledger_source_api import mapping_bytes,source_bytes; print(json.dumps([base64.b64encode(f()).decode() for f in (mapping_bytes,source_bytes)]))',
    ], { encoding: 'utf8' })
    const [mapping, ledger] = JSON.parse(raw) as string[]
    const mimeType = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    await page.getByLabel('فایل اصلی نگاشت ۱۴۰۴').setInputFiles({
      name: 'mapping_1404.xlsx', mimeType, buffer: Buffer.from(mapping, 'base64'),
    })
    await page.getByRole('button', { name: 'پیش‌نمایش شیت Data', exact: true }).click()
    await expect(page.getByText(/آمادهٔ تأیید/)).toBeVisible()
    await page.getByRole('button', { name: 'تأیید و ثبت نسخه', exact: true }).click()
    await expect(page.getByText('نسخهٔ ۱ با ۱ ردیف ثبت شد.', { exact: true })).toBeVisible()
    await expect(page.getByLabel('فایل اصلی دفتر ۱۴۰۴')).toBeEnabled()
    await page.getByLabel('فایل اصلی دفتر ۱۴۰۴').setInputFiles({
      name: 'source_1404.xlsx', mimeType, buffer: Buffer.from(ledger, 'base64'),
    })
    await page.getByRole('button', { name: 'پیش‌نمایش کل دفتر', exact: true }).click()
    const preview = page.getByLabel('نتیجه پیش‌نمایش دفتر ۱۴۰۴')
    await expect(preview.getByText('۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳', { exact: true })).toBeVisible()
    await expect(preview.getByText('شرح فرعی', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'تأیید و ثبت نسخه دفتر', exact: true }).click()
    await expect(page.getByText('نسخه دفتر ۱ با ۱ ردیف ثبت شد.', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'مشاهده ردیف‌ها', exact: true }).click()
    const browser = page.getByLabel('مرور ردیف‌های ثبت‌شده')
    await expect(browser.getByText(/شرح فرعی/)).toBeVisible()
    await page.reload()
    await page.getByLabel('باز کردن دورهٔ ذخیره‌شده').selectOption(String(yearId))
    await page.getByRole('button', { name: 'مشاهده ردیف‌ها', exact: true }).click()
    await expect(browser.getByText(/شرح فرعی/)).toBeVisible()
    await expect(browser.getByText('۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳', { exact: true })).toBeVisible()
  })

})
