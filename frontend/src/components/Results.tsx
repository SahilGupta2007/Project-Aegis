import { Fragment, useState } from 'react'
import { ArrowRight, ExternalLink, FileText, PanelRight } from 'lucide-react'
import type { Claim, Evidence, Inspection } from '../types'
import { safeLink } from '../history'
import { inlineClaimSpans } from '../inlineClaims'
import { passagePresentation } from '../passageClassification'
import { Status } from './Status'
import { Diagnostics } from './Diagnostics'
import { EvidenceGraph } from './EvidenceGraph'

function EvidencePassage({ evidence: e }: { evidence: Evidence }) {
  const passage = passagePresentation(e)
  const scores = e.nli ? [
    ['Entailment', e.nli.entailment, 'good-text'],
    ['Contradiction', e.nli.contradiction, 'bad-text'],
    ['Neutral', e.nli.neutral, ''],
  ] as const : []
  return <article className="evidence">
    <div className="source-title">
      <span><small>{e.source_name}</small><strong>{e.title}</strong></span>
      {safeLink(e.url) && <a href={safeLink(e.url)} target="_blank" rel="noopener noreferrer" aria-label={`Open source: ${e.title}`}><ExternalLink size={15}/></a>}
    </div>
    <span className="tag">Relevance {e.retrieval_score.toFixed(2)} · {e.ranking_method}</span>
    <span className={`tag passage-label ${passage.tone}`}>{passage.label}</span>
    <blockquote>{e.snippet}</blockquote>
    {!e.independent && <p className="warn-text">User context. It does not provide independent corroboration.</p>}
    {e.evidence_support_score != null ? <>
      <p className="mono muted">Evidence Support: {e.evidence_support_score.toFixed(2)} · Binary entailment</p>
      <p className="muted">Binary support omits neutral. Low support alone cannot establish contradiction.</p>
    </> : scores.length ? <div className="score-bars" aria-label="Three-way NLI scores">
      {scores.map(([label, value, tone]) => <div className={`score-row ${tone}`} key={label}>
        <span>{label}</span><span className="score-track"><span style={{ width: `${value * 100}%` }}/></span><span className="mono">{value.toFixed(2)}</span>
      </div>)}
    </div> : <p className="muted">{e.verifier_error ? `Verifier unavailable: ${e.verifier_error}` : 'No verifier score recorded for this passage.'}</p>}
    {e.deterministic_conflict && <p className="warn-text">Aligned deterministic factual conflict detected.</p>}
    {e.temporal_mismatch && <p className="warn-text">Temporal mismatch: {e.temporal_mismatch.replaceAll('_', ' ')}.</p>}
    <div className="flags">{Object.entries(e.mismatches).filter(([, value]) => value).map(([key]) => <span key={key}>{key.replaceAll('_', ' ')}</span>)}</div>
  </article>
}

function ClaimEvidence({ claim, index, result, onWikidata }: { claim: Claim; index: number; result: Inspection; onWikidata?: (claim: string) => void }) {
  const binary = claim.verification_method.includes('binary_entailment')
  return <article className="claim spotlight" aria-label={`Claim ${index + 1} evidence`}>
    <p className="claim-index">CLAIM {String(index + 1).padStart(2, '0')}</p>
    <h3>{claim.text}</h3>
    <div className="claim-meta"><Status value={claim.status}/><span className="tag">Risk {claim.risk_score.toFixed(2)}</span></div>
    <ul className="reasons">{claim.decision_reasons.map((reason, i) => <li key={i}>{reason}</li>)}</ul>
    {onWikidata && <button className="handoff" type="button" onClick={() => onWikidata(claim.text)}>Check in Wikidata <ArrowRight size={14}/></button>}
    {claim.supporting_evidence_count !== undefined && <p className="muted">Passages: {claim.supporting_evidence_count} supporting · {claim.contradicting_evidence_count} conflicting · {claim.ambiguous_evidence_count} ambiguous. Multiple passages from one article are one source page.</p>}
    {claim.evidence.map((e, i) => <EvidencePassage evidence={e} key={i}/>)}
    {!claim.evidence.length && <p className="muted">No source passages retrieved.</p>}
    <details className="technical"><summary>Technical details</summary><div className="disclosure">
      {result.telemetry.extraction_mode && <p>Extraction: {result.telemetry.extraction_mode}. Contextualized: {claim.contextualized ? 'yes' : 'no'}.{claim.source_quote && <> Answer quote: “{claim.source_quote}” (sentence {claim.source_sentence_index ?? 'unmapped'}).</>}</p>}
      {claim.shadow && <div>
        <p>Rule verifier: {claim.rule_status ?? claim.status} · Learned shadow: {claim.shadow.status ?? 'UNAVAILABLE'} · {claim.shadow.agree == null ? 'DEGRADED' : claim.shadow.agree ? 'AGREEMENT' : 'DISAGREEMENT'}</p>
        <p className="muted">Shadow only — does not affect guardrail decision. {claim.shadow.reason}</p>
      </div>}
      <pre>{JSON.stringify({
        verification_method: claim.verification_method, score_is_calibrated: claim.score_is_calibrated,
        contradiction_strength: claim.contradiction_strength, shadow: claim.shadow,
        signals: Object.fromEntries(Object.entries(claim.signals).filter(([key]) => !binary || !['max_entailment', 'max_contradiction', 'max_neutral'].includes(key))),
      }, null, 2)}</pre>
    </div></details>
  </article>
}

export function Results({ result, loading = false, legacyVerifier = false, onSample, onWikidata }: {
  result: Inspection | null; loading?: boolean; legacyVerifier?: boolean; onSample?: (prompt: string) => void; onWikidata?: (claim: string) => void;
}) {
  const [selected, setSelected] = useState<number | null>(0)
  const claim = selected === null ? undefined : result?.claims[selected]
  const t = result?.telemetry
  const answer = result && <AnswerNode result={result} selected={selected} onSelect={setSelected}/>
  return <div className="graph-studio">
    <EvidenceGraph result={result} selected={claim ? selected : null} onSelect={setSelected}
      answer={answer} loading={loading} onSample={onSample} legacyVerifier={legacyVerifier}/>
    <aside className="graph-inspector glass" aria-label="Evidence inspector">
      <div className="dock-heading"><h2><PanelRight size={16}/>Inspector</h2><span className="tag">{result ? 'Inspection trace' : 'Awaiting inspection'}</span></div>
      <div className="inspector-content">
        {result ? <>
          <div className={`verdict-banner verdict-${result.verdict.toLowerCase()}`}>
            <Status value={result.verdict}/><p>{result.decision_reasons.join(' ') || 'Reason unavailable.'}</p>
          </div>
          <Diagnostics result={result} section="summary"/>
          <label className="inspector-picker">Evidence focus
            <select value={claim && selected !== null ? selected : ''} onChange={event => setSelected(event.target.value === '' ? null : Number(event.target.value))}>
              <option value="">Inspection overview</option>
              {result.claims.map((item, index) => <option key={item.claim_id} value={index}>Claim {index + 1} · {item.text}</option>)}
            </select>
          </label>
          {claim && selected !== null ? <div key={claim.claim_id} className="detail-reveal" aria-live="polite">
            <ClaimEvidence claim={claim} index={selected} result={result} onWikidata={onWikidata}/>
          </div> : <p className="muted">{result.claims.length ? 'Select a claim to inspect its full passages and scores.' : 'No verifiable claims were extracted.'}</p>}
          <Diagnostics result={result} section="trace"/>
          <details className="technical"><summary>Inspection metadata</summary><pre>{JSON.stringify({
            request_id: result.request_id, threshold: result.threshold, risk_score_kind: result.risk_score_kind, telemetry: t,
          }, null, 2)}</pre></details>
        </> : <>
          <Diagnostics result={null} section="summary"/>
          <p className="muted inspector-empty">Verdict, evidence, and measured timings appear here after an inspection.</p>
        </>}
      </div>
    </aside>
  </div>
}

function AnswerNode({ result, selected, onSelect }: { result: Inspection; selected: number | null; onSelect: (index: number) => void }) {
  const { telemetry: t, claims } = result
  const spans = inlineClaimSpans(result.primary_response, claims)
  const displayMode = t.verifier_provider === 'local_onnx' ? 'Local ONNX'
    : t.verification_mode === 'binary_entailment' ? 'Binary entailment' : 'Three-way NLI'
  return <section aria-label="Primary response">
    <div className="card-heading"><h2><FileText size={15}/>Primary response</h2><Status value={result.verdict}/></div>
    {t.verification_mode && <div className="meta-strip">
      <span className="tag">Verification mode: {displayMode}{t.verifier_model ? ` · ${t.verifier_model}` : ''}</span>
      <span className="muted">Retrieval: {t.retrieval_provider === 'wikipedia' || !t.retrieval_provider ? 'Wikipedia' : t.retrieval_provider}{t.retrieval_status ? ` · ${t.retrieval_status.replaceAll('_', ' ')}` : ''}{t.verifier_status ? ` / Verifier: ${t.verifier_status.replaceAll('_', ' ')}` : ''}</span>
    </div>}
    <div className="answer node-answer-scroll" data-native-scroll>
      {spans.map((span, i) => <Fragment key={span.start}>
        {result.primary_response.slice(spans[i - 1]?.end ?? 0, span.start)}
        <span role="button" tabIndex={0} className={`inline-claim tone-${claims[span.claimIndex].status.toLowerCase()}`}
          aria-label={`Inspect inline claim ${span.claimIndex + 1}: ${result.primary_response.slice(span.start, span.end)}`}
          aria-pressed={span.claimIndex === selected} onClick={() => onSelect(span.claimIndex)}
          onKeyDown={event => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault()
              onSelect(span.claimIndex)
            }
          }}>
          {result.primary_response.slice(span.start, span.end)}<sup>[{span.claimIndex + 1}]</sup>
        </span>
      </Fragment>)}
      {result.primary_response.slice(spans.at(-1)?.end ?? 0)}
    </div>
    {(t.extraction_failure || t.grounding_warning || t.claim_coverage_warning || t.provider_failures.length > 0) && <div className="notice trace-notice">
      {t.extraction_failure && <p>Extraction uncertainty: factual coverage could not be established.</p>}
      {t.grounding_warning && <p>Claim grounding warning: some claims could not be mapped safely to the answer or context.</p>}
      {t.claim_coverage_warning && <p>Coverage warning: {(t.claim_coverage_ratio * 100).toFixed(0)}% estimated lexical coverage.</p>}
      {t.provider_failures.length > 0 && <p>Degraded providers: {t.provider_failures.join(' · ')}.</p>}
    </div>}
    {t.retrieval_ranking === 'lexical_fallback' && <p className="muted fallback-note">Wikipedia passages were ranked by local lexical overlap. The local NLI policy still applies.</p>}
  </section>
}
