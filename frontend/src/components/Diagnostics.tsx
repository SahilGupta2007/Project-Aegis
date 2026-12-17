import { Activity, ChartNoAxesCombined } from 'lucide-react'
import type { Inspection } from '../types'

export function Diagnostics({ result, section }: { result: Inspection | null; section?: 'summary' | 'trace' }) {
  const t = result?.telemetry
  const phases = t ? [
    ['Generation', t.generation_latency_ms],
    ['Coverage check', t.coverage_latency_ms],
    ['Retrieval', t.retrieval_latency_ms],
    ['Embeddings', t.embedding_latency_ms],
    ...(t.ranking_latency_ms === undefined ? [] : [['Ranking', t.ranking_latency_ms] as const]),
    [t.verifier_provider === 'local_onnx' ? 'Local ONNX' : 'Verifier', t.nli_latency_ms],
    ['Decision', t.verification_latency_ms],
    ...(t.shadow_model_status && t.shadow_model_status !== 'disabled' ? [['Shadow', t.shadow_total_latency_ms ?? 0] as const] : []),
  ] as const : []
  const phaseTotal = Math.max(1, phases.reduce((total, [, duration]) => total + duration, 0))
  let offset = 0
  return <section className="diagnostic-block">
    {!section && <div className="card-heading"><h2><ChartNoAxesCombined size={16}/>Diagnostics</h2><span className="eyebrow">TRACE</span></div>}
    {section !== 'trace' && <>
    <p className="risk-label">Review priority</p>
    <div className="risk-number">{result ? result.risk_score.toFixed(2) : '—'}<span> / 1.00</span></div>
    <div className="risk-track" aria-hidden="true"><div style={{ width: `${(result?.risk_score ?? 0) * 100}%` }}/></div>
    <p className="muted">{result?.risk_score_kind === 'learned_uncalibrated_risk' ? 'Learned risk ranking, uncalibrated.' : 'Heuristic score, not calibrated.'}</p>
    <dl className="metrics">
      <div><dt>Atomic claims</dt><dd>{result?.summary.total_verifiable_claims ?? '—'}</dd></div>
      <div><dt>Supported</dt><dd className="good-text">{result?.summary.supported ?? '—'}</dd></div>
      <div><dt>Contradicted</dt><dd className="bad-text">{result?.summary.contradicted ?? '—'}</dd></div>
      <div><dt>Insufficient</dt><dd className="warn-text">{result?.summary.insufficient_evidence ?? '—'}</dd></div>
    </dl>
    </>}
    {section !== 'summary' && <>
    <div className="chart-heading"><h3><Activity size={14}/>Pipeline latency</h3><span className="mono">{t ? `${t.total_latency_ms.toFixed(0)} ms` : '—'}</span></div>
    {t ? <>
      <dl className="waterfall">{phases.map(([name, duration]) => {
        const start = offset
        offset += duration
        return <div key={name}><dt>{name}</dt><dd className="waterfall-track" aria-hidden="true"><span style={{ left: `${start / phaseTotal * 100}%`, width: `${duration / phaseTotal * 100}%` }}/></dd><dd className="mono">{duration.toFixed(1)} ms</dd></div>
      })}</dl>
      <p className="muted">Measured phase durations shown in sequence. This view does not show concurrent call timing.</p>
    </> : <p className="muted trace-empty">Timing appears after an inspection.</p>}
    {t?.embedding_provider && <p className="muted diagnostic-note">Embeddings: {t.embedding_provider === 'cloudflare' ? 'Cloudflare' : 'Hugging Face'} · {t.embedding_model}{t.embedding_pooling ? ` · ${t.embedding_pooling} pooling` : ''} · {t.embedding_status?.replaceAll('_', ' ') ?? 'not used'}.</p>}
    {t?.retrieval_ranking && <p className="muted">Ranking: {t.retrieval_ranking.replaceAll('_', ' ')}.</p>}
    {t?.shadow_model_status && <details className="technical"><summary>Learned shadow comparison</summary><div className="disclosure">
      <p>Model: {t.shadow_model_status}. Evaluated: {t.shadow_claims_evaluated ?? 0} claims.</p>
      <p>Agreements: {t.shadow_agreements ?? 0} · Disagreements: {t.shadow_disagreements ?? 0}{t.shadow_agreement_rate != null ? ` · Agreement ${(t.shadow_agreement_rate * 100).toFixed(0)}%` : ''}</p>
      <p className="muted">Shadow only. Agreement compares outputs with rules and does not measure accuracy.</p>
    </div></details>}
    </>}
  </section>
}
