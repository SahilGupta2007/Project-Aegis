import { useEffect, useRef, useState } from 'react'
import { Activity, History as HistoryIcon, ShieldCheck, X } from 'lucide-react'
import { getHealth, inspect } from './api'
import { appendHistory, HISTORY_KEY, parseHistory } from './history'
import type { Health, HistoryEntry, Inspection } from './types'
import { Playground } from './components/Playground'
import { Results } from './components/Results'
import { History } from './components/History'
import { StructuredFactVerification } from './components/StructuredFactVerification'
import { ResearchDemonstration } from './components/ResearchDemonstration'
import fixtures from '../../backend/benchmark_results/structured_verification/evaluation_final/demonstration_fixtures.json'
import { spotlight } from './spotlight'

const views = [
  ['live', 'Live Graph'],
  ['wikidata', 'Wikidata'],
  ['saved', `Saved Demo (${fixtures.cases.length})`],
] as const
type View = typeof views[number][0]

export default function App() {
  const [mode, setMode] = useState<View>(() => new URLSearchParams(window.location.search).get('demo') === 'structured' ? 'saved' : 'live')
  const [prompt, setPrompt] = useState('')
  const [structuredClaim, setStructuredClaim] = useState('')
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
  const drawer = useRef<HTMLDialogElement>(null)
  const tabs = useRef<Array<HTMLButtonElement | null>>([])
  const useLiveServices = mode !== 'saved'

  useEffect(() => {
    if (!useLiveServices) return
    let mounted = true
    getHealth().then(h => {
      if (mounted) { setHealth(h); setHealthError('') }
    }).catch(e => { if (mounted) setHealthError(e.message) })
    return () => { mounted = false }
  }, [useLiveServices])

  function selectMode(next: View) {
    const url = new URL(window.location.href)
    if (next === 'saved') url.searchParams.set('demo', 'structured')
    else url.searchParams.delete('demo')
    window.history.replaceState(null, '', url)
    setMode(next)
  }

  function save(next: HistoryEntry[]) {
    historyRef.current = next
    setEntries(next)
    try { localStorage.setItem(HISTORY_KEY, JSON.stringify(next)); setStorageError('') }
    catch { setStorageError('Browser storage is unavailable or full. History changes could not be saved.') }
  }

  function loadInspection(inspection: Inspection) {
    if (active.current) return
    setResult(inspection)
    setPrompt(inspection.prompt)
    setThreshold(inspection.threshold)
    setError('')
    drawer.current?.close()
    selectMode('live')
    window.scrollTo(0, 0)
  }

  async function run() {
    if (active.current || !prompt.trim()) return
    active.current = true
    setLoading(true)
    setError('')
    setResult(null)
    try {
      const next = await inspect(prompt.trim(), threshold)
      setResult(next)
      save(appendHistory(historyRef.current, next))
    } catch (e) { setError(e instanceof Error ? e.message : 'Inspection failed') }
    finally { active.current = false; setLoading(false) }
  }

  const embeddingProvider = result?.telemetry.embedding_provider ?? health?.embedding_provider ?? 'huggingface'
  const embeddingKey = `${embeddingProvider}_embeddings`
  const legacyVerifier = (result?.telemetry.verifier_provider ?? health?.verifier_provider) === 'huggingface'
  const structuredEnabled = Boolean(health?.structured_verification_enabled)
  const providerRows = [
    ['groq', 'Groq'], ['wikipedia', 'Wikipedia'], [embeddingKey, 'Embeddings'],
    legacyVerifier ? ['huggingface_nli', 'Hosted HF (legacy)'] : ['local_onnx_nli', 'Local ONNX NLI'],
    ['wikidata', 'Wikidata'],
  ]

  return <div className="app-shell">
    <header className="topbar glass">
      <div className="command-brand">
        <div className="brand"><span className="brand-icon"><ShieldCheck size={17}/></span><strong>Project Aegis</strong><span className="version">v0.2</span></div>
        {mode !== 'saved' && <details className="command-popover providers-popover">
          <summary aria-label="Live provider status"><Activity size={13}/>Providers</summary>
          <div className="popover-panel glass">
            <p className="preview-caption"><strong>Research preview.</strong> Findings can be wrong or inconclusive.</p>
            <div className="health-bar" aria-label="Provider status">
              {providerRows.map(([key, label]) => {
                const status = result?.telemetry.providers[key] ?? health?.provider_observations?.[key]?.code ?? health?.providers[key]
                const fallback = key === embeddingKey && result?.telemetry.retrieval_ranking === 'lexical_fallback'
                return <div key={key} title={key === embeddingKey ? embeddingProvider : undefined}>
                  <span className={`dot ${status === 'healthy' ? 'dot-good' : status === 'configured' ? 'dot-info' : status && status !== 'not_used' ? 'dot-warn' : ''}`}/>
                  <span>{label}</span>
                  <small>{fallback ? 'lexical fallback' : status?.replaceAll('_', ' ') || (healthError ? 'unreachable' : key === 'wikidata' && health ? 'off' : 'checking')}</small>
                </div>
              })}
            </div>
            <p className="muted">Status comes from configuration, provider observations, or the selected trace.</p>
          </div>
        </details>}
      </div>
      <div className="mode-switch" role="tablist" aria-label="Inspection mode">
        {views.map(([id, label], index) => <button
          key={id} ref={node => { tabs.current[index] = node }} id={`tab-${id}`} role="tab"
          type="button" aria-selected={mode === id} aria-controls={`view-${id}`} tabIndex={mode === id ? 0 : -1}
          onClick={() => selectMode(id)}
          onKeyDown={event => {
            const { key } = event
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(key)) return
            event.preventDefault()
            const next = key === 'Home' ? 0 : key === 'End' ? views.length - 1
              : (index + (key === 'ArrowRight' ? 1 : -1) + views.length) % views.length
            selectMode(views[next][0])
            tabs.current[next]?.focus()
          }}
        >{label}</button>)}
      </div>
      <div className="command-actions">
        {mode === 'live' && <Playground prompt={prompt} setPrompt={setPrompt} threshold={threshold} setThreshold={setThreshold} loading={loading} onRun={run} localVerifier={health?.verifier_provider !== 'huggingface'}/>}
        <button className="history-toggle" type="button" aria-haspopup="dialog" onClick={() => drawer.current?.showModal()}>
          <HistoryIcon size={15}/>History <span className="count">{entries.length}</span>
        </button>
      </div>
    </header>

    <main onPointerMove={spotlight}>
      {storageError && <p className="notice" role="status">{storageError}</p>}
      <section className="view-reveal" id="view-live" role="tabpanel" aria-labelledby="tab-live" hidden={mode !== 'live'}>
        {(error || (healthError && !result)) && <p className="canvas-alert notice" role={error ? 'alert' : 'status'}>{error || healthError}</p>}
        <Results key={result?.request_id ?? 'pending'} result={result} loading={loading}
          legacyVerifier={health?.verifier_provider === 'huggingface'} onSample={sample => {
            setPrompt(sample)
            document.getElementById('prompt')?.focus()
          }} onWikidata={claim => {
            setStructuredClaim(claim)
            selectMode('wikidata')
            tabs.current[1]?.focus()
          }}/>
      </section>

      <section className="view-reveal companion-view" id="view-wikidata" role="tabpanel" aria-labelledby="tab-wikidata" hidden={mode !== 'wikidata'}>
        {healthError && <p className="notice" role="status">{healthError}</p>}
        <StructuredFactVerification enabled={structuredEnabled} prompt={prompt} claim={structuredClaim} setClaim={setStructuredClaim} suggestions={result?.claims.map(c => c.text)}/>
      </section>

      <section className="view-reveal" id="view-saved" role="tabpanel" aria-labelledby="tab-saved" hidden={mode !== 'saved'}>
        {mode === 'saved' && <ResearchDemonstration/>}
      </section>
    </main>

    <dialog ref={drawer} className="history-drawer" aria-label="Inspection history" onClick={event => {
      if (event.target === event.currentTarget) drawer.current?.close()
    }}>
      <div className="drawer-body">
        <button className="icon-button drawer-close" type="button" aria-label="Close history" onClick={() => drawer.current?.close()}><X size={17}/></button>
        <History entries={entries} onClear={() => save([])} onSelect={loadInspection} loading={loading}/>
        {storageError && <p className="notice" role="status">{storageError}</p>}
      </div>
    </dialog>
  </div>
}
