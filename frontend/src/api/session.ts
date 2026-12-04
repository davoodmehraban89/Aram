/**
 * Client side of R1 session auth (booklet 2.1).
 *
 * The bearer token lives in sessionStorage only: it is never written to disk,
 * never put in a URL, and disappears when the tab closes. The desktop launch
 * grant lives there too. Identity is whatever the server says it is — the UI
 * never sends an `actor` field.
 */

const TOKEN_KEY = 'aram.token'
const GRANT_KEY = 'aram.launch'
const BASE = '/api/v1'

export interface Identity {
  username: string
  display_name: string
  role: string
}

let identity: Identity | null = null
let version = 0
const listeners = new Set<() => void>()

function notify() {
  version += 1
  listeners.forEach((fn) => fn())
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function getSnapshot(): number {
  return version
}

/** Read per call, so a logout in another tab takes effect immediately. */
export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function getIdentity(): Identity | null {
  return identity
}

export function getLaunchGrant(): string | null {
  return sessionStorage.getItem(GRANT_KEY)
}

export function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const grant = getLaunchGrant()
  if (grant) headers['X-Aram-Launch'] = grant
  return headers
}

export function setSession(newToken: string, who: Identity): void {
  identity = who
  sessionStorage.setItem(TOKEN_KEY, newToken)
  notify()
}

export function setIdentity(who: Identity): void {
  identity = who
  notify()
}

export function clearSession(): void {
  identity = null
  sessionStorage.removeItem(TOKEN_KEY)
  notify()
}

/** Exchange the desktop launcher's one-time token, then scrub it from the URL. */
export async function initLaunch(): Promise<void> {
  const match = /(?:^|[#&])launch=([^&]+)/.exec(window.location.hash)
  if (!match) return
  const oneTime = decodeURIComponent(match[1])
  // Remove the fragment first: a reload must never replay a consumed token.
  window.history.replaceState(null, '', window.location.pathname + window.location.search)
  const res = await fetch(`${BASE}/auth/launch`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token: oneTime }),
  })
  if (res.ok) {
    const body = (await res.json()) as { grant: string }
    sessionStorage.setItem(GRANT_KEY, body.grant)
    notify()
  }
}
