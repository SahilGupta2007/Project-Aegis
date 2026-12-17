import type { ExperimentalInspection, Health, Inspection, StructuredInspection } from './types'
import { isInspection } from './history'

const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

const ERROR_MESSAGES: Record<string, string> = {
  not_configured: 'The provider is not configured. Ask the service operator to check its credentials.',
  rate_limited: 'The provider is rate-limited. Please wait before trying again.',
  service_busy: 'All inspection slots are busy. Please try again shortly.',
  timeout: 'A provider timed out. Verification could not complete.',
  inspection_timeout: 'The inspection timed out. No guardrail decision was returned.',
  internal_error: 'The backend could not complete this inspection. Use the request ID when reporting it.',
  invalid_request: 'The request was invalid. Check the prompt and threshold.',
  request_too_large: 'The request exceeded the service input limit.',
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 185_000)
  try {
    const response = await fetch(`${BASE}${path}`, { ...options, signal: controller.signal })
    const data = await response.json().catch(() => null)
    if (!response.ok) {
      const message = ERROR_MESSAGES[data?.error] || `Inspection service unavailable (HTTP ${response.status}).`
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
export const inspectStructured = (input: { claims?: string[]; prompt?: string; use_nli_fallback: boolean; compare_nli?: boolean }) => request<StructuredInspection>(
  '/api/guardrail/inspect-structured',
  { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) },
)
export const inspectExperimentalLocalNLI = (prompt: string, retrieval_strategy: 'baseline' | 'candidate_v1' = 'baseline') => request<ExperimentalInspection>(
  '/api/experimental/inspect-local-nli',
  { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt, retrieval_strategy }) },
)
export async function inspect(prompt: string, threshold: number): Promise<Inspection> {
  const result = await request<unknown>('/api/guardrail/inspect', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt, threshold }),
  })
  if (!isInspection(result)) throw new Error('The API returned an incompatible inspection response.')
  return result
}
