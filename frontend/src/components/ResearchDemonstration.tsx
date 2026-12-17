import { useRef, useState } from 'react'
import { Archive, ArrowUpRight } from 'lucide-react'
import fixtures from '../../../backend/benchmark_results/structured_verification/evaluation_final/demonstration_fixtures.json'
import type { StructuredResult } from '../types'
import { StructuredResultDetails } from './StructuredResultDetails'

const researchDemonstrations = fixtures.cases
const filters = ['All', 'Supported', 'Contradicted', 'Insufficient'] as const

export function ResearchDemonstration() {
  const [index, setIndex] = useState(0)
  const [filter, setFilter] = useState<typeof filters[number]>('All')
  const options = useRef<Array<HTMLButtonElement | null>>([])
  const records = researchDemonstrations.map((record, i) => ({ record, i })).filter(({ record }) =>
    filter === 'All' || record.result.status === `STRUCTURED_${filter.toUpperCase()}`,
  )
  const selectedIndex = records.some(record => record.i === index) ? index : records[0].i
  const selected = researchDemonstrations[selectedIndex]
  return <section className="research-demo" aria-label="Saved research demonstration">
    <div className="view-heading"><span className="eyebrow">SAVED RESEARCH DEMONSTRATION</span><h1><Archive size={21}/>Structured facts, traceable statements</h1></div>
    <div className="demo-grid">
      <section className="demo-rail glass">
        <div className="card-heading"><h2>Saved cases</h2><span className="count">{records.length} / {researchDemonstrations.length}</span></div>
        <div className="demo-filters" role="group" aria-label="Filter saved cases">
          {filters.map(label => <button type="button" key={label} aria-pressed={filter === label} onClick={() => setFilter(label)}>{label}</button>)}
        </div>
        <div role="listbox" aria-label="Saved cases" className="demo-list">
          {records.map(({ record, i }, position) => {
            const verdict = record.result.status.replace('STRUCTURED_', '')
            const tone = verdict === 'SUPPORTED' ? 'good' : verdict === 'CONTRADICTED' ? 'bad' : 'warn'
            return <button
              className="demo-case spotlight" key={record.original_request_id} type="button" role="option"
              aria-selected={i === selectedIndex} tabIndex={i === selectedIndex ? 0 : -1}
              ref={node => { options.current[i] = node }} onClick={() => setIndex(i)}
              onKeyDown={event => {
                const { key } = event
                if (!['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(key)) return
                event.preventDefault()
                const last = records.length - 1
                const next = key === 'Home' ? 0 : key === 'End' ? last
                  : Math.max(0, Math.min(last, position + (key === 'ArrowUp' ? -1 : 1)))
                const nextIndex = records[next].i
                setIndex(nextIndex)
                options.current[nextIndex]?.focus()
              }}
            >
              <span className="step-index">{String(i + 1).padStart(2, '0')}</span>
              <span className="demo-case-copy"><span>{record.claim.replace(/\s*\[Q\d+\]/g, '')}</span><span className={`status ${tone}`}>{verdict.replaceAll('_', ' ')}</span></span>
              <ArrowUpRight size={13} aria-hidden="true"/>
            </button>
          })}
        </div>
      </section>
      <section className="demo-detail spotlight" aria-label="Saved case details">
        <div className="snapshot-note"><Archive size={15}/><p><strong>Historical snapshot</strong> · A developer-assisted Wikidata response, not a fresh live check. No backend or inference API is used.</p></div>
        <div className="detail-reveal" key={selected.original_request_id} aria-live="polite">
          <ol className="statement-route" aria-label="Claim to statement to value">
            <li><span>Claim</span><strong>{selected.result.parsed?.negated ? 'Negated assertion' : 'Factual assertion'}</strong></li>
            <li><span>Statement lookup</span><strong>{selected.result.parsed?.property_id ?? 'No mapped property'}</strong></li>
            <li><span>Claimed value</span><strong>{selected.result.parsed?.value ?? 'Unavailable'}</strong></li>
          </ol>
          <StructuredResultDetails result={selected.result as unknown as StructuredResult}/>
          <div className="meta-strip"><span className="tag">Historical retrieval time: {selected.original_retrieved_at ?? 'Not recorded'}</span><span className="tag">Saved policy replay: {selected.result.latency_ms.toFixed(1)} ms</span></div>
          <details className="technical"><summary>Saved-record provenance and research limits</summary><div className="disclosure">
            <p>Original request: {selected.original_request_id}</p>
            <p>Entity selection: explicitly recorded developer-selected QIDs. Replay latency excludes the original network request.</p>
            <p>Source capture SHA-256: {fixtures.source_sha256}</p>
            <p>Frozen structured policy SHA-256: {fixtures.policy_sha256}</p>
            <p>These records do not establish verification accuracy or independent human validation. Reference records were not independently checked. The frozen automatic evaluation remains 0/30 because of Wikimedia maxlag. Assisted evaluation is unmeasured.</p>
            <p>For the Eiffel Tower example, stored official-opening dates agree on the year 1889 and differ on the day.</p>
          </div></details>
        </div>
      </section>
    </div>
  </section>
}
