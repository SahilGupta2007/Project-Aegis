import type { Health, Inspection } from './types'
import { isInspection } from './history'

const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 185_000)
  try {
    const response = await fetch(`${BASE}${path}`, { ...options, signal: controller.signal })
    const data = await response.json().catch(() => null)
    if (!response.ok) {
      const message = data?.error || `HTTP ${response.status}`
      throw new Error(`${message}${data?.provider ? ` (${data.provider})` : ''}${data?.request_id ? ` · Request ${data.request_id}` : ''}`)
    }
    if (!data) throw new Error('The API returned an unreadable response. Check VITE_API_BASE_URL.')
    return data as T
  } catch (error) {
    if (controller.signal.aborted) throw new Error('Inspection timed out. The provider may be cold-starting; try again shortly.')
    if (error instanceof TypeError) throw new Error('Cannot reach the API. Check the backend URL, service, and allowed origins.')
    throw error
  } finally { clearTimeout(timeout) }
}

export const getHealth = () => request<Health>('/api/health')
export async function inspect(prompt: string, threshold: number): Promise<Inspection> {
  const result = await request<unknown>('/api/guardrail/inspect', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt, threshold }),
  })
  if (!isInspection(result)) throw new Error('The API returned an incompatible inspection response.')
  return result
}
