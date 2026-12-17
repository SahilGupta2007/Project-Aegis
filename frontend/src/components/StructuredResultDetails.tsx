import type { StructuredResult } from '../types'
import { safeLink } from '../history'
import { structuredReferenceLabel } from './structuredReferences'
import { structuredFinding } from './verificationReasons'
import { VerificationExplanation } from './VerificationExplanation'

const propertyNames: Record<string, string> = { P50: 'Author', P36: 'Capital', P1619: 'Official opening date' }

function statementValue(value: unknown, row: StructuredResult) {
  if (value == null) return 'No recorded value'
  if (typeof value !== 'object') return String(value)
  if ('id' in value && typeof value.id === 'string') {
    return row.object?.qid === value.id && row.object.label ? `${row.object.label} (${value.id})` : value.id
  }
  if ('time' in value && typeof value.time === 'string') {
    const date = value.time.split('T')[0].replace(/^\+0*/, '')
    if ('precision' in value && value.precision === 9) return date.replace(/-\d\d-\d\d$/, '')
    if ('precision' in value && value.precision === 10) return date.replace(/-\d\d$/, '')
    return date
  }
  return 'See exact value below'
}

export function StructuredResultDetails({ result: row, onSelectClaim }: { result: StructuredResult; onSelectClaim?: (claim: string) => void }) {
  const tone = row.status === 'STRUCTURED_SUPPORTED' ? 'good' : row.status === 'STRUCTURED_CONTRADICTED' ? 'bad' : 'warn'
  return <div className="structured-result">
    <h3 className={`status ${tone}`}>{structuredFinding(row.status)}</h3><p className="structured-claim-text">{row.claim}</p>
    <p className="muted">Method: Wikidata exact entity–property–value matching. Experimental only; no production guardrail authority.</p>
    <VerificationExplanation method="structured" status={row.status} reason={row.reason}/>
    <dl className="fact-metadata">
      <div><dt>Subject</dt><dd>{row.subject ? <a href={safeLink(row.subject.url)} target="_blank" rel="noreferrer">{row.subject.label} ({row.subject.qid})</a> : 'Unresolved / not available'}</dd></div>
      <div><dt>Relation</dt><dd>{row.parsed ? [propertyNames[row.parsed.property_id], row.parsed.property_id].filter(Boolean).join(' · ') : 'Unsupported / unparsed'}</dd></div>
      <div><dt>Object</dt><dd>{row.object ? `${row.object.label ?? row.object.value ?? 'Unknown'} ${row.object.qid ?? ''}` : 'Unresolved / not available'}</dd></div>
      <div><dt>Claimed value</dt><dd>{row.parsed?.value ?? 'Not available'}</dd></div>
    </dl>
    {Object.entries(row.candidates).filter(([, values]) => values.length > 1).map(([kind, values]) => <div key={kind}>
      <p>Choose the intended {kind}; no automatic guess:</p>{values.map(v => onSelectClaim
        ? <button key={v.qid} type="button" onClick={() => onSelectClaim(v.claim)}>{v.label} ({v.qid}) — {v.description || 'no description'}</button>
        : <p key={v.qid}>{v.label} ({v.qid}) — {v.description || 'no description'}</p>)}
    </div>)}
    {!row.statements.length && <p className="muted">No applicable statement record is available. Absence is not contradiction.</p>}
    {row.statements.map(statement => <article key={statement.id} className="evidence">
      <div className="source-title"><strong>Statement value</strong><a href={safeLink(statement.source_url)} target="_blank" rel="noreferrer">Source ↗</a></div>
      <p>{statementValue(statement.value, row)}</p>
      <p className="muted">{statement.rank} · {statement.matches ? 'Matches claimed value' : 'Does not match claimed value'} · {statement.applicability}</p>
      <p className="warn-text">{structuredReferenceLabel(statement.references)}</p>
      <details className="technical"><summary>Exact value, qualifiers and reference records</summary><pre>{JSON.stringify({ id: statement.id, value: statement.value, qualifiers: statement.qualifiers, references: statement.references }, null, 2)}</pre></details>
    </article>)}
  </div>
}
