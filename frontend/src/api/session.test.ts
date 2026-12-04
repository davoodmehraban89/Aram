import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  authHeaders,
  clearSession,
  getIdentity,
  getLaunchGrant,
  getSnapshot,
  getToken,
  initLaunch,
  setIdentity,
  setSession,
  subscribe,
} from './session'

const admin = { username: 'root', display_name: 'مدیر', role: 'admin' }

afterEach(() => {
  clearSession()
  sessionStorage.clear()
  window.history.replaceState(null, '', '/')
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('session (R1)', () => {
  it('stores the token and identity and notifies subscribers', () => {
    const listener = vi.fn()
    const unsub = subscribe(listener)
    const before = getSnapshot()
    setSession('tok-1', admin)
    expect(getToken()).toBe('tok-1')
    expect(getIdentity()?.username).toBe('root')
    expect(getSnapshot()).toBe(before + 1)
    expect(listener).toHaveBeenCalledTimes(1)
    unsub()
    setSession('tok-2', admin)
    expect(listener).toHaveBeenCalledTimes(1)
  })

  it('builds auth headers from the token and the launch grant', () => {
    expect(authHeaders()).toEqual({})
    setSession('tok-1', admin)
    sessionStorage.setItem('aram.launch', 'grant-1')
    expect(authHeaders()).toEqual({ Authorization: 'Bearer tok-1', 'X-Aram-Launch': 'grant-1' })
    expect(getLaunchGrant()).toBe('grant-1')
  })

  it('clears the session and notifies subscribers', () => {
    setSession('tok-1', admin)
    const listener = vi.fn()
    const unsub = subscribe(listener)
    clearSession()
    expect(getToken()).toBeNull()
    expect(getIdentity()).toBeNull()
    expect(listener).toHaveBeenCalledTimes(1)
    unsub()
  })

  it('sets identity without touching the token', () => {
    setIdentity({ username: 'analyst', display_name: 'تحلیلگر', role: 'analyst' })
    expect(getIdentity()?.role).toBe('analyst')
    expect(getToken()).toBeNull()
  })

  it('exchanges a launch fragment for a grant and scrubs the URL', async () => {
    window.history.replaceState(null, '', '/#launch=one-time-123')
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ grant: 'grant-xyz' }) })
    vi.stubGlobal('fetch', fetchMock)
    await initLaunch()
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/auth/launch', expect.objectContaining({ method: 'POST' }))
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ token: 'one-time-123' })
    expect(getLaunchGrant()).toBe('grant-xyz')
    expect(window.location.hash).toBe('')
  })

  it('does nothing when there is no launch fragment', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    await initLaunch()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('does not store a grant when the launch exchange fails', async () => {
    window.history.replaceState(null, '', '/#launch=bad-token')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, json: async () => ({}) }))
    await initLaunch()
    expect(getLaunchGrant()).toBeNull()
  })
})
