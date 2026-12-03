import { expect, test } from '@playwright/test'

test('renders the Aram workbench heading (RTL)', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /آرام/ })).toBeVisible()
})

test('counter increments on click', async ({ page }) => {
  await page.goto('/')
  const button = page.getByRole('button')
  await button.click()
  await expect(button).toHaveText(/شمارش: 1/)
})
