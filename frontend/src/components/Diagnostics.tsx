import { Activity, ChartNoAxesCombined } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import type { Inspection } from '../types'

export function Diagnostics({ result }: { result: Inspection | null }) {
  const t = result?.telemetry
  const data = t ? [
    { name: 'Generation', ms: t.generation_latency_ms }, { name: 'Coverage', ms: t.coverage_latency_ms },
    { name: 'Retrieval', ms: t.retrieval_latency_ms }, { name: 'Embeddings', ms: t.embedding_latency_ms },
    { name: 'Verifier', ms: t.nli_latency_ms }, { name: 'Decision', ms: t.verification_latency_ms },
    ...(t.shadow_model_status && t.shadow_model_status !== 'disabled' ? [{ name: 'Shadow', ms: t.shadow_total_latency_ms ?? 0 }] : []),
  ] : []
  return <aside className="card diagnostics">
    <div className="card-heading"><h2><ChartNoAxesCombined size={18} />Diagnostics</h2><span className="eyebrow">LIVE TRACE</span></div>
    <div className="risk-label">OVERALL REVIEW PRIORITY</div>
    <div className="risk-number">{result ? result.risk_score.toFixed(2) : '—'}<span>/ 1.00</span></div>
    <div className="risk-track"><div style={{ width: `${(result?.risk_score || 0) * 100}%` }} /></div>
    <p className="muted">{result?.risk_score_kind === 'learned_uncalibrated_risk' ? 'Learned, uncalibrated risk ranking.' : 'Heuristic score, not a calibrated probability.'}</p>
    <div className="metrics">
      <div><strong>{result?.summary.total_verifiable_claims ?? '—'}</strong><span>Atomic claims</span></div>
      <div><strong className="good-text">{result?.summary.supported ?? '—'}</strong><span>Supported</span></div>
      <div><strong className="bad-text">{result?.summary.contradicted ?? '—'}</strong><span>Contradicted</span></div>
      <div><strong className="warn-text">{result?.summary.insufficient_evidence ?? '—'}</strong><span>Insufficient evidence</span></div>
    </div>
    {t?.shadow_model_status && <details className="technical"><summary>Learned shadow comparison</summary>
      <p>Model: {t.shadow_model_status}. Evaluated: {t.shadow_claims_evaluated ?? 0} claims.</p>
      <p>Agreements: {t.shadow_agreements ?? 0} · Disagreements: {t.shadow_disagreements ?? 0}{t.shadow_agreement_rate != null ? ` · Agreement ${(t.shadow_agreement_rate * 100).toFixed(0)}%` : ''}</p>
      <p className="muted">Shadow only — does not affect guardrail decision. Agreement measures comparison with rules, not accuracy.</p>
    </details>}
    <div className="chart-heading"><span><Activity size={15} />Pipeline latency</span><strong>{t ? `${(t.total_latency_ms / 1000).toFixed(2)}s` : '—'}</strong></div>
    {t ? <><div className="latency-chart" role="img" aria-label={data.map(d => `${d.name}: ${d.ms} milliseconds`).join(', ')}>
      <ResponsiveContainer width="100%" height="100%"><BarChart data={data} layout="vertical" margin={{ left: 0, right: 14 }}>
        <XAxis type="number" tick={{ fill: '#99a9bf', fontSize: 10 }} axisLine={false} tickLine={false} unit="ms" />
        <YAxis type="category" dataKey="name" width={83} tick={{ fill: '#b8c5d8', fontSize: 11 }} axisLine={false} tickLine={false} />
        <Tooltip contentStyle={{ background: '#192331', border: '1px solid #3b4c62', borderRadius: 8, color: '#e8eef7' }} cursor={{ fill: '#1d2a3d' }} formatter={value => [`${Number(value).toFixed(1)} ms`, 'Measured']} />
        <Bar dataKey="ms" fill="#68b4cb" radius={[0, 3, 3, 0]} barSize={12} isAnimationActive={false} />
      </BarChart></ResponsiveContainer></div><p className="muted">Wall-clock time per phase; concurrent calls overlap.</p></> : <div className="chart-empty"><Activity size={25}/><p>A trace will appear after your first inspection.</p></div>}
    <div className="principle"><span className="eyebrow">THE AEGIS PRINCIPLE</span><p>Agreement is not evidence.<br />Every factual claim needs a source.</p></div>
  </aside>
}
