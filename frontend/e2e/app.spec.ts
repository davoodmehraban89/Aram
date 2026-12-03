import { expect, test } from '@playwright/test'

test('renders the Aram workbench heading (RTL)', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /آرام/ })).toBeVisible()
})

test('shows the company setup form before a year exists', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('button', { name: 'ایجاد' })).toBeVisible()
  await expect(page.getByLabel('کد شرکت')).toBeVisible()
  await expect(page.getByLabel('نام شرکت')).toBeVisible()
  await expect(page.getByLabel('سال مالی')).toBeVisible()
})
