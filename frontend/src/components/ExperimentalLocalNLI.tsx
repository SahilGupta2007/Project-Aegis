import { useState } from 'react'
import { inspectExperimentalLocalNLI } from '../api'
import type { ExperimentalInspection } from '../types'
import { sameExperimentalInput, type ExperimentalInput } from './experimentalInput'
import { VerificationExplanation } from './VerificationExplanation'

export function ExperimentalLocalNLI({ prompt, availability, onSelectClaim }: { prompt: string; availability: 'enabled' | 'disabled' | 'unreachable' | 'checking'; onSelectClaim?: (claim: string) => void }) {
  const [result, setResult] = useState<{ input: ExperimentalInput; data: ExperimentalInspection } | null>(null)
  const [error, setError] = useState<{ input: ExperimentalInput; message: string } | null>(null)
  const [loading, setLoading] = useState(false)
  const [strategy, setStrategy] = useState<'baseline' | 'candidate_v1'>('baseline')
  const input = { prompt, strategy }
  const visibleResult = result && sameExperimentalInput(result.input, input) ? result.data : null
  const visibleError = error && sameExperimentalInput(error.input, input) ? error.message : ''
  const modelMissing = visibleResult?.provider_failures.some(failure => failure.includes('local_nli: model_missing'))

  async function run() {
    const submitted = { prompt, strategy }
    setLoading(true); setError(null); setResult(null)
    try { setResult({ input: submitted, data: await inspectExperimentalLocalNLI(prompt.trim(), strategy) }) }
    catch (e) { setError({ input: submitted, message: e instanceof Error ? e.message : 'Experimental inspection failed' }) }
    finally { setLoading(false) }
  }

  return <section className="card playground experimental-panel" aria-label="Experimental local NLI">
    <div className="card-heading"><h2>Experimental local NLI</h2><span className="eyebrow">DEV ONLY</span></div>
    <p>Experimental local verification — not the production guardrail decision.</p>
    <p className="eyebrow">LIVE INSPECTION · Wikipedia + local ONNX NLI</p>
    <p className="muted">Status: {modelMissing ? 'Model missing' : availability === 'enabled' ? 'Enabled' : availability === 'unreachable' ? 'Backend unreachable' : availability === 'checking' ? 'Checking backend' : 'Disabled'} · Groq + Wikipedia + Cloudflare + local ONNX</p>
    {availability === 'disabled' && <p>Local NLI is disabled in backend development configuration.</p>}
    {availability === 'unreachable' && <p>Cannot reach the local backend. Start FastAPI on 127.0.0.1:8000 and check the frontend API URL.</p>}
    {modelMissing && <p role="alert">Pinned local ONNX model files are missing. Check the configured model path.</p>}
    <label className="experimental-field-label" htmlFor="experimental-retrieval">Experimental retrieval strategy </label>
    <div className="experimental-actions">
      <select id="experimental-retrieval" value={strategy} disabled={loading} onChange={e => setStrategy(e.target.value as 'baseline' | 'candidate_v1')}>
        <option value="baseline">Baseline</option><option value="candidate_v1">Candidate: subject and relation coverage</option>
      </select>
      <button type="button" disabled={availability !== 'enabled' || !prompt.trim() || loading} onClick={run}>
        {loading ? 'Inspecting…' : 'Run experimental inspection'}
      </button>
    </div>
    {visibleError && <p role="alert">{visibleError}</p>}
    {visibleResult && <div aria-live="polite">
      <p>Question inspected: {result?.input.prompt}</p>
      <p><strong>Generated answer:</strong> {visibleResult.primary_response}</p>
      <p>Model: {visibleResult.model_id} · Embeddings: {visibleResult.embedding_status} · Total: {visibleResult.latency_ms.total.toFixed(0)} ms</p>
      <p>Retrieval: {visibleResult.retrieval_strategy ?? 'baseline'}</p>
      {visibleResult.extraction_warning && <p>Extraction warning — all experimental claims abstained.</p>}
      {visibleResult.provider_failures.map((failure, index) => <p key={index}>Provider: {failure}</p>)}
      {visibleResult.claims.map((claim, index) => <details key={`${index}-${claim.text}`} className="technical" open>
        <summary>EXPERIMENTAL {claim.experimental_status.replaceAll('_', ' ')}: {claim.text}</summary>
        <VerificationExplanation method="local_nli" status={claim.experimental_status} reason={claim.reason}/>
        {onSelectClaim && <button type="button" onClick={() => onSelectClaim(claim.text)}>Use in structured verifier</button>}
        <p>Wikipedia: {claim.retrieval_diagnostics?.error ? `degraded (${claim.retrieval_diagnostics.error})` : claim.evidence.length ? 'evidence selected' : 'no selected evidence'} · Local ONNX: {claim.provider_status ?? 'not used'}</p>
        {claim.retrieval_diagnostics && <details className="technical"><summary>Evidence selection diagnostics</summary>
          <p>Queries: {claim.retrieval_diagnostics.queries.join(' | ')}</p>
          <p>Candidates: {claim.retrieval_diagnostics.candidate_count}{visibleResult.retrieval_strategy === 'candidate_v1' ? ` · Subject/relation eligible: ${claim.retrieval_diagnostics.relevant_count}` : ' · Baseline embedding order'}</p>
          {claim.retrieval_diagnostics.candidates.map((candidate, candidateIndex) => <div key={candidateIndex}>
            <p>{candidate.selected ? 'Selected' : 'Rejected'} · {candidate.title} · {candidate.reason} · Relevance {candidate.retrieval_score.toFixed(3)}</p>
            <p>{candidate.snippet}</p>
          </div>)}
        </details>}
        {claim.evidence.map((evidence, evidenceIndex) => <div key={evidenceIndex}>
          <p>Evidence: {evidence.snippet}</p>
          {evidence.url && <a href={evidence.url} target="_blank" rel="noreferrer">{evidence.title || evidence.url}</a>}
          {evidence.local_nli && <p>Entailment {evidence.local_nli.entailment_score.toFixed(3)} · Contradiction {evidence.local_nli.contradiction_score.toFixed(3)} · Neutral {evidence.local_nli.neutral_score.toFixed(3)} · NLI {evidence.local_nli.inference_ms?.toFixed(1) ?? '—'} ms</p>}
        </div>)}
      </details>)}
    </div>}
  </section>
}
