import { expect, type Page } from '@playwright/test'

export const ADMIN = { username: 'root', password: 'supersecret' }

/**
 * Establish a real server-side session through the UI (R1, booklet 2.1).
 *
 * The first-admin bootstrap is attempted over the API and is expected to fail
 * with 401 once users exist — that is the one-time property. The login itself
 * always goes through the login form, so the e2e exercises the real token path.
 */
export async function loginAsAdmin(page: Page): Promise<void> {
  await page.request.post('/api/v1/users', { data: ADMIN })
  await page.goto('/')
  await page.getByLabel('نام کاربری').fill(ADMIN.username)
  await page.getByLabel('گذرواژه').fill(ADMIN.password)
  await page.getByRole('button', { name: 'ورود', exact: true }).click()
  await expect(page.getByRole('button', { name: 'ایجاد' })).toBeVisible({ timeout: 30000 })
}
