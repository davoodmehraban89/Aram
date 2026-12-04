import { expect, test } from '@playwright/test'
import { ADMIN, loginAsAdmin } from './helpers'

// Real-session e2e: runs against the live FastAPI backend proxied at /api.
// Skipped when no backend is present so a frontend-only run stays green;
// CI sets ARAM_E2E_BACKEND=1 with uvicorn running on a throwaway database.
const backendEnabled = process.env.ARAM_E2E_BACKEND === '1'

test.describe('real session (R1)', () => {
  test.skip(!backendEnabled, 'requires the backend (ARAM_E2E_BACKEND=1)')

  test('bootstrap once, log in, work, log out, and be locked out again', async ({ page }) => {
    await loginAsAdmin(page)

    // A real session unlocks the workbench and the identity comes from the server.
    await expect(page.getByRole('button', { name: 'خروج' })).toBeVisible()
    await expect(page.getByText('root (admin)')).toBeVisible()

    // An authenticated read works through the UI's token.
    const me = await page.request.get('/api/v1/auth/me', {
      headers: {
        Authorization: `Bearer ${await page.evaluate(() => sessionStorage.getItem('aram.token'))}`,
      },
    })
    expect(me.status()).toBe(200)
    expect((await me.json()).username).toBe(ADMIN.username)

    // Logout revokes the session server-side and returns the UI to the gate.
    const token = await page.evaluate(() => sessionStorage.getItem('aram.token'))
    await page.getByRole('button', { name: 'خروج' }).click()
    await expect(page.getByRole('button', { name: 'ورود', exact: true })).toBeVisible()
    const afterLogout = await page.request.get('/api/v1/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
    })
    expect(afterLogout.status()).toBe(401)
  })

  test('the browser cannot reach data without a token, even claiming actor=admin', async ({
    page,
  }) => {
    await page.goto('/')
    const forged = await page.request.post('/api/v1/years/1/approve', { data: { actor: 'admin' } })
    expect(forged.status()).toBe(401)
    const read = await page.request.get('/api/v1/audit')
    expect(read.status()).toBe(401)
    const users = await page.request.get('/api/v1/users?actor=admin')
    expect(users.status()).toBe(401)
  })

  test('a wrong password never creates a session', async ({ page }) => {
    await page.request.post('/api/v1/users', { data: ADMIN })
    await page.goto('/')
    await page.getByLabel('نام کاربری').fill(ADMIN.username)
    await page.getByLabel('گذرواژه').fill('definitely-wrong')
    await page.getByRole('button', { name: 'ورود', exact: true }).click()
    await expect(page.getByRole('alert')).toBeVisible()
    await expect(page.getByRole('button', { name: 'ایجاد' })).toHaveCount(0)
    expect(await page.evaluate(() => sessionStorage.getItem('aram.token'))).toBeNull()
  })
})
