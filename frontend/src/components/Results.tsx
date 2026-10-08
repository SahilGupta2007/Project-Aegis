import { ChevronDown, ExternalLink, FileSearch, MessageSquareText } from 'lucide-react'
import type { Inspection } from '../types'
import { safeLink } from '../history'
import { Status } from './Status'

export function Results({ result, loading = false }: { result: Inspection | null; loading?: boolean }) {
  if (!result && loading) return <section className="card empty-result" aria-busy="true"><FileSearch size={30}/><h2>Inspection in progress</h2><p>Generating an answer, extracting claims, and checking available evidence.<br/>Remote providers may take a moment. No verdict has been issued.</p></section>
  if (!result) return <section className="card empty-result"><FileSearch size={30} /><h2>Evidence before confidence.</h2><p>Run an inspection to see the generated answer,<br />atomic claims, and the evidence behind each verdict.</p><div className="empty-steps">GENERATE <span>→</span> RETRIEVE <span>→</span> VERIFY</div></section>
  return <>
    <section className="card response-panel">
      <div className="card-heading"><h2><MessageSquareText size={18} />Primary response</h2><span className="eyebrow">02 / OUTPUT</span></div>
      <p className="muted">Production verdict: rule verifier authority.</p>
      <div className={`verdict-banner verdict-${result.verdict.toLowerCase()}`}><Status value={result.verdict}/><p>{result.decision_reasons.join(' ')}</p></div>
      <p className="answer">{result.primary_response}</p>
      {result.telemetry.extraction_failure && <p className="notice">Extraction uncertainty: factual coverage could not be established. This inspection requires review.</p>}
      {result.telemetry.grounding_warning && <p className="notice">Claim grounding warning: one or more extracted propositions could not be safely mapped to the answer/context.</p>}
      {result.telemetry.verification_mode && <p className="muted">Verification mode: {result.telemetry.verification_mode === 'binary_entailment' ? 'Binary entailment' : 'Three-way NLI'} · {result.telemetry.verifier_model} · {result.telemetry.verifier_status?.replaceAll('_', ' ')}. Retrieval: {result.telemetry.retrieval_status?.replaceAll('_', ' ')}.</p>}
      {result.telemetry.claim_coverage_warning && <p className="notice">Coverage warning: factual content may be missing from the claims below. Estimated lexical coverage: {(result.telemetry.claim_coverage_ratio * 100).toFixed(0)}%.</p>}
      {result.telemetry.provider_failures.length > 0 && <p className="notice">Degraded providers: {result.telemetry.provider_failures.join(' · ')}. Verification is incomplete.</p>}
    </section>
    <section className="card claims-panel"><div className="card-heading"><h2><FileSearch size={18}/>Claim inspector <span className="count">{result.claims.length}</span></h2><span className="eyebrow">03 / EVIDENCE</span></div>
      {!result.claims.length && <p className="muted">No verifiable claims were extracted. See response metadata for coverage warnings.</p>}
      {result.claims.map((claim, index) => <details className={`claim claim-${claim.status.toLowerCase()}`} key={claim.claim_id} open={claim.status === 'CONTRADICTED' || undefined}>
        <summary><span className="claim-index">{String(index + 1).padStart(2, '0')}</span><div><p>{claim.text}</p><Status value={claim.status}/><span className="claim-risk">Risk {claim.risk_score.toFixed(2)}</span></div><ChevronDown size={16}/></summary>
        <div className="claim-body"><ul className="reasons">{claim.decision_reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
          {claim.supporting_evidence_count !== undefined && <p className="muted">Passages: {claim.supporting_evidence_count} supporting · {claim.contradicting_evidence_count} conflicting · {claim.ambiguous_evidence_count} ambiguous. Multiple passages from one article are one source page.</p>}
          {claim.evidence.map((e, i) => <article className="evidence" key={`${e.url}-${i}`}>
            <div className="source-title"><span>{e.source_name} · {e.title}</span>{safeLink(e.url) && <a href={safeLink(e.url)} target="_blank" rel="noopener noreferrer" aria-label={`Open source: ${e.title}`}><ExternalLink size={15}/></a>}</div>
            <blockquote>{e.snippet}</blockquote>
            {!e.independent && <p className="warn-text">User context; not independent corroboration.</p>}
            <div className="evidence-scores"><span>Relevance {e.retrieval_score.toFixed(2)} · {e.ranking_method}</span>{e.evidence_support_score != null ? <span>Evidence Support: {e.evidence_support_score.toFixed(2)} · Binary entailment</span> : e.nli ? <><span>Three-way NLI</span><span className="good-text">Entailment {e.nli.entailment.toFixed(2)}</span><span className="bad-text">Contradiction {e.nli.contradiction.toFixed(2)}</span><span>Neutral {e.nli.neutral.toFixed(2)}</span></> : <span className="warn-text">Verifier unavailable{e.verifier_error ? `: ${e.verifier_error}` : ''}</span>}</div>
            {e.evidence_support_score != null && <p className="muted">Binary support excludes the neutral class. Low support alone does not establish contradiction.</p>}
            {e.deterministic_conflict && <p className="warn-text">Aligned deterministic factual conflict detected.</p>}
            <div className="flags">{Object.entries(e.mismatches).filter(([, value]) => value).map(([key]) => <span key={key}>{key.replaceAll('_', ' ')}</span>)}</div>
          </article>)}
          {!claim.evidence.length && <p className="muted">No source passages retrieved.</p>}
          <details className="technical"><summary>Technical details</summary>
            {result.telemetry.extraction_mode && <p>Extraction: {result.telemetry.extraction_mode}. Contextualized: {claim.contextualized ? 'yes' : 'no'}.{claim.source_quote && <> Answer quote: “{claim.source_quote}” (sentence {claim.source_sentence_index ?? 'unmapped'}).</>}</p>}
            {claim.shadow && <div>
              <p>Rule verifier: <strong>{claim.rule_status ?? claim.status}</strong><br />Learned shadow: <strong>{claim.shadow.status ?? 'UNAVAILABLE'}</strong><br />Status: {claim.shadow.agree === null ? 'DEGRADED' : claim.shadow.agree ? 'AGREEMENT' : 'DISAGREEMENT'}</p>
              <p className="muted">Shadow only — does not affect guardrail decision.</p>
              <p className="muted">{claim.shadow.reason} Scores are uncalibrated.</p>
            </div>}
            <pre>{JSON.stringify({ verification_method: claim.verification_method, score_is_calibrated: claim.score_is_calibrated, contradiction_strength: claim.contradiction_strength, shadow: claim.shadow, signals: Object.fromEntries(Object.entries(claim.signals).filter(([key]) => !claim.verification_method.includes('binary_entailment') || !['max_entailment', 'max_contradiction', 'max_neutral'].includes(key))) }, null, 2)}</pre></details>
        </div>
      </details>)}
      <details className="technical"><summary>Inspection metadata</summary><pre>{JSON.stringify({ request_id: result.request_id, threshold: result.threshold, risk_score_kind: result.risk_score_kind, telemetry: result.telemetry }, null, 2)}</pre></details>
    </section>
  </>
}
