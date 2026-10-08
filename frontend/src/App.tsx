import { useEffect, useRef, useState } from 'react'
import { Activity, ArrowUpRight, ShieldCheck, TriangleAlert } from 'lucide-react'
import { getHealth, inspect } from './api'
import { appendHistory, HISTORY_KEY, parseHistory } from './history'
import type { Health, HistoryEntry, Inspection } from './types'
import { Playground } from './components/Playground'
import { Diagnostics } from './components/Diagnostics'
import { Results } from './components/Results'
import { History } from './components/History'

export default function App() {
  const [prompt, setPrompt] = useState('')
  const [threshold, setThreshold] = useState(0.75)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [storageError, setStorageError] = useState('')
  const [result, setResult] = useState<Inspection | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [healthError, setHealthError] = useState('')
  const [entries, setEntries] = useState<HistoryEntry[]>(() => {
    try { return parseHistory(localStorage.getItem(HISTORY_KEY)) } catch { return [] }
  })
  const active = useRef(false)
  const historyRef = useRef(entries)
  useEffect(() => { let mounted = true
    getHealth().then(h => { if (mounted) setHealth(h) }).catch(e => { if (mounted) setHealthError(e.message) })
    return () => { mounted = false }
  }, [])

  function save(next: HistoryEntry[]) {
    historyRef.current = next
    setEntries(next)
    try { localStorage.setItem(HISTORY_KEY, JSON.stringify(next)); setStorageError('') }
    catch { setStorageError('Browser storage is unavailable or full. This session remains usable, but history changes could not be saved.') }
  }
  async function run() {
    if (active.current || !prompt.trim()) return
    active.current = true; setLoading(true); setError(''); setResult(null)
    try { const next = await inspect(prompt.trim(), threshold); setResult(next); save(appendHistory(historyRef.current, next)) }
    catch (e) { setError(e instanceof Error ? e.message : 'Inspection failed') }
    finally { active.current = false; setLoading(false) }
  }
  const providers = result?.telemetry.providers || health?.providers || {}
  return <div className="app-shell">
    <header className="topbar"><a href="#" className="brand"><span className="brand-icon"><ShieldCheck size={24}/></span><span>PROJECT <strong>AEGIS</strong><small>EVIDENCE CONSOLE</small></span></a><div className="header-right"><span className="version">v0.1 / RESEARCH PREVIEW</span><a href="#history">Local history<ArrowUpRight size={14}/></a></div></header>
    <main>
      <div className="page-title"><div><div className="eyebrow">LLM RELIABILITY / OBSERVABILITY</div><h1>Trust starts with evidence.</h1><p>Evidence-Grounded LLM Reliability &amp; Observability</p></div><span className="workspace-tag"><Activity size={14}/>Inspection workspace</span></div>
      <section className="health-bar" aria-label="Provider status">{[['groq', 'Groq'], ['huggingface_embeddings', 'Embeddings'], ['huggingface_nli', 'Evidence verifier'], ['wikipedia', 'Wikipedia']].map(([key, label]) => <div key={key}><span className={`dot ${providers[key] === 'healthy' ? 'dot-good' : providers[key] === 'configured' ? 'dot-info' : 'dot-warn'}`}/><span>{label}</span><small>{providers[key]?.replaceAll('_', ' ') || (healthError ? 'unreachable' : 'checking')}</small></div>)}<div className="health-latency"><Activity size={14}/>{result ? `${(result.telemetry.total_latency_ms / 1000).toFixed(2)}s end to end` : 'No measured trace'}</div></section>
      <p className="health-caption">{result ? 'Provider results from the selected inspection.' : 'Configuration status only. Live availability is checked during inspection.'}</p>
      {healthError && !result && <div className="notice" role="status">{healthError}</div>}
      {error && <div className="error" role="alert"><TriangleAlert size={18}/><span>{error}</span></div>}
      {storageError && <div className="notice" role="status">{storageError}</div>}
      <div className="workspace-grid"><div className="main-column"><Playground prompt={prompt} setPrompt={setPrompt} threshold={threshold} setThreshold={setThreshold} loading={loading} onRun={run}/><div aria-live="polite"><Results result={result} loading={loading}/></div></div><Diagnostics result={result}/></div>
      <div id="history"><History entries={entries} onClear={() => save([])} onSelect={r => { if (!loading) { setResult(r); setPrompt(r.prompt); setThreshold(r.threshold); setError(''); window.scrollTo({ top: 0, behavior: 'smooth' }) } }}/></div>
    </main><footer><span><ShieldCheck size={14}/>Project Aegis</span><span>Available evidence ≠ universal truth. NLI can be wrong.</span><span>STATELESS BACKEND · LOCAL HISTORY</span></footer>
  </div>
}
