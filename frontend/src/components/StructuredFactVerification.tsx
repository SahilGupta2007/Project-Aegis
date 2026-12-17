import { useState } from 'react'
import { Database, PanelRight } from 'lucide-react'
import { inspectStructured } from '../api'
import type { StructuredInspection } from '../types'
import { StructuredResultDetails } from './StructuredResultDetails'

const examples = [
  ['Authorship', 'Pride and Prejudice was written by Jane Austen.'],
  ['Capitals', 'Canberra is the capital of Australia.'],
  ['Opening Years', 'The Eiffel Tower opened in 1889.'],
] as const

export function StructuredFactVerification({ enabled, prompt, claim, setClaim, suggestions = [] }: {
  enabled: boolean; prompt: string; claim: string; setClaim: (value: string) => void; suggestions?: string[];
}) {
  const [fallback, setFallback] = useState(false)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<{ key: string; data: StructuredInspection } | null>(null)
  const [error, setError] = useState<{ key: string; message: string } | null>(null)
  const key = JSON.stringify([prompt, claim, fallback])
  const current = result?.key === key ? result.data : null
  async function run(generate: boolean) {
    const submitted = key
    setLoading(true); setResult(null); setError(null)
    try {
      const data = await inspectStructured({ ...(generate ? { prompt } : { claims: [claim] }), use_nli_fallback: fallback, compare_nli: fallback })
      setResult({ key: submitted, data })
    } catch (e) { setError({ key: submitted, message: e instanceof Error ? e.message : 'Structured inspection failed' }) }
    finally { setLoading(false) }
  }
  return <section className="companion-studio" aria-label="Structured Fact Verification">
    <div className="companion-workspace">
    <div className="card experimental-panel glass spotlight">
    <div className="card-heading"><h2><Database size={16}/>Claim composer</h2><span className="eyebrow">WIKIDATA COMPANION</span></div>
    <p className="muted">Check Wikidata statements and recorded references. Experimental findings have no production guardrail authority.</p>
    <p className="muted">{enabled ? 'Wikidata companion enabled' : 'Disabled — set AEGIS_STRUCTURED_VERIFICATION_ENABLED=true on the backend'}</p>
    <label className="experimental-field-label" htmlFor="structured-claim">Atomic claim (reuse or edit; no generation request)</label>
    <textarea id="structured-claim" value={claim} onChange={e => setClaim(e.target.value)} maxLength={600} rows={3}/>
    {suggestions.length > 0 && <div className="experimental-actions">
      {suggestions.map((text, index) => <button type="button" key={index} onClick={() => setClaim(text)}>Reuse extracted claim {index + 1}</button>)}
    </div>}
    <div className="starter-chips relation-examples" aria-label="Supported relation examples">
      {examples.map(([label, value]) => <button type="button" key={label} onClick={() => setClaim(value)}>{label}</button>)}
    </div>
    <label className="experimental-checkbox"><input type="checkbox" checked={fallback} onChange={e => setFallback(e.target.checked)}/> Compare with local NLI and use it for unresolved claims (Wikipedia + Cloudflare requests)</label>
    <div className="experimental-actions">
      <button className="primary" type="button" disabled={!enabled || loading || !claim.trim()} onClick={() => run(false)}>Verify with Wikidata</button>
      <button type="button" disabled={!enabled || loading || !prompt.trim()} onClick={() => run(true)}>Generate and verify question</button>
    </div>
    {loading && <p role="status">Checking structured statements…</p>}
    {error?.key === key && <p role="alert">{error.message}</p>}
    </div>
    </div>
    <aside className="statement-dock glass" aria-label="Statement inspector">
    <div className="dock-heading"><h2><PanelRight size={16}/>Statement inspector</h2><span className="tag">Live Wikidata</span></div>
    <div className="inspector-content">
    {!current && <p className="muted">Verify a claim to see its matched entity, statement, and references here.</p>}
    {current && <div aria-live="polite">
      {current.primary_response && <p>Generated answer: {current.primary_response}</p>}
      <p>Request {current.request_id} · {current.latency_ms.toFixed(0)} ms · Extraction: {current.extraction_mode}</p>
      {current.extraction_warning && <p>Extraction uncertainty requires review.</p>}
      {current.claims.map(({ structured: row, nli, combined_status, disagreement }, index) => <details key={index} className="technical" open>
        <summary>{row.status.replaceAll('_', ' ')}: {row.claim}</summary>
        <StructuredResultDetails result={row} onSelectClaim={setClaim}/>
        <p className="muted">Live request latency: {row.latency_ms.toFixed(0)} ms</p>
        {nli && <p>Experimental NLI: {nli.claims[0]?.experimental_status ?? 'unavailable'} · {nli.claims[0]?.reason ?? nli.provider_failures.join(', ')}</p>}
        <p>Combined experimental finding: {combined_status.replaceAll('_', ' ')}{disagreement ? ' · METHODS DISAGREE — review required' : ''}</p>
      </details>)}
    </div>}
    </div>
    </aside>
  </section>
}
