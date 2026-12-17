import { afterEach, describe, expect, it, vi } from 'vitest'
import { getHealth, inspectStructured } from './api'

afterEach(() => vi.unstubAllGlobals())

it('runs a supplied claim through the Wikidata companion without generation', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ claims: [] })))
  vi.stubGlobal('fetch', fetch)
  const input = { claims: ['The Eiffel Tower opened in 1889.'], use_nli_fallback: false }
  await inspectStructured(input)
  expect(fetch).toHaveBeenCalledWith(expect.stringMatching(/\/api\/guardrail\/inspect-structured$/), expect.objectContaining({
    method: 'POST', body: JSON.stringify(input),
  }))
})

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
