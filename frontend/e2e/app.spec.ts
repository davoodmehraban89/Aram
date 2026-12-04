import { expect, test } from '@playwright/test'

test('renders the Aram workbench heading (RTL)', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: /آرام/ })).toBeVisible()
})

test('shows the login screen, not the workbench, without a session (R1)', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('button', { name: 'ورود', exact: true })).toBeVisible()
  await expect(page.getByLabel('نام کاربری')).toBeVisible()
  await expect(page.getByLabel('گذرواژه')).toBeVisible()
  // No data surface is reachable before login.
  await expect(page.getByRole('button', { name: 'ایجاد' })).toHaveCount(0)
  await expect(page.getByLabel('کد شرکت')).toHaveCount(0)
  await expect(page.getByText('بارگذاری دفتر کل')).toHaveCount(0)
})

test('the legacy pilot workbench is not served at the root (R1)', async ({ page }) => {
  const response = await page.goto('/')
  expect(response?.status()).toBe(200) // the React app, not the old HTML page
  await expect(page.getByText('میز کار پایلوت')).toHaveCount(0)
  const pilot = await page.request.get('/api/v1/pilot/meta')
  expect(pilot.status()).toBe(404)
})
