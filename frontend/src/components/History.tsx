import { History as HistoryIcon, Trash2 } from 'lucide-react'
import type { HistoryEntry, Inspection } from '../types'
import { Status } from './Status'

export function History({ entries, onSelect, onClear, loading = false }: { entries: HistoryEntry[]; onSelect: (r: Inspection) => void; onClear: () => void; loading?: boolean }) {
  return <section className="card history"><div className="card-heading"><h2><HistoryIcon size={18}/>Inspection history <span className="count">{entries.length}</span></h2><button className="quiet" disabled={!entries.length} onClick={onClear}><Trash2 size={14}/>Clear history</button></div>
    <p className="muted history-note">Stored only in this browser, up to 100 inspections. Prompts and evidence remain here until cleared.</p>
    {!entries.length ? <div className="history-empty">Your inspection history starts here.</div> : <div className="table-scroll"><table><thead><tr><th>Time</th><th>Prompt</th><th>Verdict</th><th>Risk</th><th>Claims</th><th>Latency</th></tr></thead><tbody>
      {entries.map(({ timestamp, result }) => <tr key={result.request_id}><td>{new Date(timestamp).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</td><td><button className="history-prompt" disabled={loading} onClick={() => onSelect(result)}>{result.prompt.slice(0, 100)}</button></td><td><Status value={result.verdict}/></td><td>{result.risk_score.toFixed(2)}</td><td>{result.summary.total_verifiable_claims}</td><td>{(result.telemetry.total_latency_ms / 1000).toFixed(2)}s</td></tr>)}
    </tbody></table></div>}
  </section>
}
