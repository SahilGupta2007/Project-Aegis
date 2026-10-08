import { afterEach, describe, expect, it, vi } from 'vitest'
import { getHealth } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('safe API failure messages', () => {
  it.each([
    ['rate_limited', 429, 'rate-limited'],
    ['inspection_timeout', 504, 'timed out'],
    ['internal_error', 500, 'could not complete'],
    ['not_configured', 503, 'not configured'],
  ])('explains %s without exposing raw server details', async (error, status, message) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error, request_id: 'safe-id' }), { status })))
    await expect(getHealth()).rejects.toThrow(message)
  })
  it('does not display unknown backend error payloads', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: 'private-stack-trace' }), { status: 500 })))
    await expect(getHealth()).rejects.toThrow('Inspection service unavailable (HTTP 500).')
  })
  it('explains network failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(getHealth()).rejects.toThrow('Cannot reach the API')
  })
})
