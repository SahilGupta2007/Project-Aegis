import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ArrowUpRight, AudioLines, FileText, Focus, GitFork, Minus, Plus } from 'lucide-react'
import { examplePrompts } from '../examplePrompts'
import { safeLink } from '../history'
import type { Claim, Inspection } from '../types'
import { passagePresentation } from '../passageClassification'
import { Status } from './Status'

type Point = { x: number; y: number }
type Camera = Point & { scale: number }
type Edge = { from: string; to: string; claim: number; tone: string }
type MeasuredEdge = Edge & { path: string }
const origin = { x: 0, y: 0, scale: 1 }

function claimTone(claim: Claim) {
  return claim.status === 'SUPPORTED' ? 'good' : claim.status === 'CONTRADICTED' ? 'bad' : 'warn'
}

function connections(result: Inspection | null): Edge[] {
  if (!result) return [
    { from: 'answer', to: 'claim-0', claim: 0, tone: 'idle' },
    { from: 'claim-0', to: 'source-0-0', claim: 0, tone: 'idle' },
  ]
  return result.claims.flatMap((claim, index) => [
    { from: 'answer', to: `claim-${index}`, claim: index, tone: claimTone(claim) },
    ...claim.evidence.map((e, i) => ({
      from: `claim-${index}`, to: `source-${index}-${i}`, claim: index, tone: passagePresentation(e).tone,
    })),
  ])
}

export function EvidenceGraph({ result, selected, onSelect, answer, loading, legacyVerifier, onSample }: {
  result: Inspection | null; selected: number | null; onSelect: (index: number) => void;
  answer?: ReactNode; loading: boolean; legacyVerifier: boolean; onSample?: (prompt: string) => void;
}) {
  const viewport = useRef<HTMLDivElement>(null)
  const world = useRef<HTMLDivElement>(null)
  const drag = useRef<{ pointer: number; x: number; y: number; camera: Camera } | null>(null)
  const viewportWidth = useRef(0)
  const [camera, setCamera] = useState<Camera>(origin)
  const [paths, setPaths] = useState<MeasuredEdge[]>([])
  const edges = useMemo(() => connections(result), [result])
  const claimCount = result?.claims.length ?? 0
  const passageCount = result?.claims.reduce((count, claim) => count + claim.evidence.length, 0) ?? 0

  useEffect(() => {
    const canvas = viewport.current
    const layout = world.current
    if (!canvas || !layout) return
    const nodes = Array.from(layout.querySelectorAll<HTMLElement>('[data-graph-node]'))
    let frame = 0
    let initial = true
    function measure() {
      if (!canvas || !layout || !canvas.clientWidth) return
      const bounds = layout.getBoundingClientRect()
      const scale = bounds.width / layout.offsetWidth
      if (!scale) return
      const vertical = getComputedStyle(layout).getPropertyValue('--vertical-graph').trim() === '1'
      const coordinates = new Map(nodes.map(node => {
        const box = node.getBoundingClientRect()
        const x = (box.left - bounds.left) / scale
        const y = (box.top - bounds.top) / scale
        const w = box.width / scale
        const h = box.height / scale
        return [node.dataset.graphNode, vertical ? {
          start: { x: x + w / 2, y: y + h }, end: { x: x + w / 2, y },
        } : {
          start: { x: x + w, y: y + h / 2 }, end: { x, y: y + h / 2 },
        }]
      }))
      setPaths(edges.flatMap(edge => {
        const a = coordinates.get(edge.from)?.start
        const b = coordinates.get(edge.to)?.end
        if (!a || !b) return []
        const bend = Math.max(16, Math.abs(vertical ? b.y - a.y : b.x - a.x) * .53)
        const handles = vertical ? `${a.x} ${a.y + bend}, ${b.x} ${b.y - bend}` : `${a.x + bend} ${a.y}, ${b.x - bend} ${b.y}`
        return [{ ...edge, path: `M ${a.x} ${a.y} C ${handles}, ${b.x} ${b.y}` }]
      }))
      if (initial || viewportWidth.current !== canvas.clientWidth) {
        initial = false
        viewportWidth.current = canvas.clientWidth
        setCamera(frameCamera(canvas, layout, false))
      }
    }
    function schedule() {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(measure)
    }
    const observer = new ResizeObserver(schedule)
    nodes.forEach(node => observer.observe(node))
    observer.observe(canvas)
    observer.observe(layout)
    schedule()
    return () => { observer.disconnect(); cancelAnimationFrame(frame) }
  }, [edges, loading])

  useEffect(() => {
    const canvas = viewport.current
    if (!canvas) return
    function wheel(event: WheelEvent) {
      if (!canvas || (event.target instanceof Element && event.target.closest('[data-native-scroll]') && !event.ctrlKey && !event.metaKey)) return
      event.preventDefault()
      const bounds = canvas.getBoundingClientRect()
      setCamera(current => zoomAround(current, Math.exp(-Math.sign(event.deltaY) * .12), event.clientX - bounds.x, event.clientY - bounds.y))
    }
    canvas.addEventListener('wheel', wheel, { passive: false })
    return () => canvas.removeEventListener('wheel', wheel)
  }, [])

  function zoom(factor: number) {
    const canvas = viewport.current
    if (canvas) setCamera(current => zoomAround(current, factor, canvas.clientWidth / 2, canvas.clientHeight / 2))
  }

  return <section className="graph-canvas" aria-label="Evidence graph" ref={viewport}
    onPointerDown={event => {
      if (event.button !== 0 || !event.isPrimary || (event.target instanceof Element && event.target.closest('[data-graph-node], button, a, input, summary, [data-graph-ui]'))) return
      drag.current = { pointer: event.pointerId, x: event.clientX, y: event.clientY, camera }
      event.currentTarget.setPointerCapture(event.pointerId)
    }}
    onPointerMove={event => {
      const start = drag.current
      if (start?.pointer === event.pointerId) setCamera({
        ...start.camera, x: start.camera.x + event.clientX - start.x, y: start.camera.y + event.clientY - start.y,
      })
    }}
    onLostPointerCapture={() => { drag.current = null }}
  >
    <header className="canvas-heading" data-graph-ui>
      <span className="canvas-icon"><GitFork size={16}/></span>
      <div><h1>Evidence graph</h1><p>{result ? `${claimCount} claim${claimCount === 1 ? '' : 's'} · ${passageCount} passage${passageCount === 1 ? '' : 's'}` : 'Answer → Claims → Sources'}</p></div>
      <span className="tag canvas-preview">Research preview</span>
    </header>

    <div className="graph-world" ref={world} style={{ transform: `translate(${camera.x}px, ${camera.y}px) scale(${camera.scale})` }}>
      <svg className="graph-edges" aria-hidden="true">
        {paths.map(edge => {
          const active = selected === edge.claim && !!result
          const dim = selected !== null && !active && !!result
          return <g className={`edge-${edge.tone}${active ? ' edge-active' : ''}${dim ? ' edge-dim' : ''}`} key={edge.to}>
            <path data-edge={`${edge.from}:${edge.to}`} d={edge.path}/>
            {active && <path className="edge-flow" d={edge.path}/>}
          </g>
        })}
      </svg>
      {result ? <>
        <div className="graph-answer">
          <p className="column-label">01 <span>Answer</span></p>
          <div className="graph-node glass spotlight" data-graph-node="answer">{answer}</div>
        </div>
        <div className="graph-trace">
          <div className="graph-labels"><p className="column-label">02 <span>Extracted claims</span></p><p className="column-label">03 <span>Source passages</span></p></div>
          {result.claims.map((claim, index) => <div className={`graph-row${selected !== null && selected !== index ? ' graph-row-dim' : ''}`} key={claim.claim_id}>
            <button type="button" data-graph-node={`claim-${index}`} className={`graph-node graph-claim glass spotlight tone-${claim.status.toLowerCase()}`}
              aria-label={`Claim ${index + 1}: ${claim.text}`} aria-pressed={selected === index} onClick={() => onSelect(index)}>
              <span className="node-meta"><span className="eyebrow">CLAIM {String(index + 1).padStart(2, '0')}</span><span className="mono muted">Risk {claim.risk_score.toFixed(2)}</span></span>
              <span className="node-claim-text">{claim.text}</span><Status value={claim.status}/>
            </button>
            <div className="source-stack">{claim.evidence.length ? claim.evidence.map((e, i) => <article
              key={`${e.url}-${i}`} className={`graph-node graph-source glass spotlight source-${passagePresentation(e).tone}`} data-graph-node={`source-${index}-${i}`}>
              <div className="source-title"><span><small>{e.source_name}</small><strong>{e.title}</strong></span>
                {safeLink(e.url) && <a href={safeLink(e.url)} target="_blank" rel="noopener noreferrer" aria-label={`Open source: ${e.title}`}><ArrowUpRight size={15}/></a>}
              </div>
              <p className="node-excerpt">{e.snippet}</p>
              <span className="tag">Relevance {e.retrieval_score.toFixed(2)} · {e.ranking_method}</span>
              <span className={`tag passage-label ${passagePresentation(e).tone}`}>{passagePresentation(e).label}</span>
            </article>) : <div className="graph-no-source muted">No passages retrieved</div>}</div>
          </div>)}
          {!result.claims.length && <p className="muted graph-no-source">No verifiable claims were extracted.</p>}
        </div>
      </> : <div className={`ghost-graph${loading ? ' graph-loading' : ''}`} aria-hidden="true">
        {([
          ['answer', '01', 'Answer', FileText],
          ['claim-0', '02', 'Claims', GitFork],
          ['source-0-0', '03', 'Sources', AudioLines],
        ] as const).map(([id, index, label, Icon]) => <div className="ghost-column" key={id}>
          <p className="column-label">{index} <span>{label}</span></p>
          <div className="graph-node ghost-node glass" data-graph-node={id}><Icon size={18}/><span className="ghost-lines"><i/><i/><i/></span><span className="ghost-port"/></div>
        </div>)}
      </div>}
    </div>

    {!result && <div className="canvas-intro" data-graph-ui>
      {loading ? <section className="pipeline-state glass" aria-busy="true">
        <h2>Inspection in progress</h2>
        <ol className="pipeline-steps">
          {['Generating Answer', 'Extracting Claims', 'Retrieving Wikipedia', legacyVerifier ? 'Scoring Hosted HF' : 'Scoring Local ONNX NLI'].map(step => <li key={step}>{step}</li>)}
        </ol>
        <p className="muted" role="status">Pipeline preview. Measured timings arrive with the result. No verdict has been issued.</p>
      </section> : <>
        <h2>Inspect an answer, one claim at a time.</h2>
        <p className="muted">Enter a prompt or start with an example.</p>
        {onSample && <div className="starter-chips">{examplePrompts.map(([label, prompt]) => <button key={label} type="button" onClick={() => onSample(prompt)}>{label}<ArrowUpRight size={12}/></button>)}</div>}
      </>}
    </div>}
    <div className="canvas-controls glass" aria-label="Graph zoom controls">
      <button type="button" aria-label="Zoom out" onClick={() => zoom(1 / 1.2)}><Minus size={15}/></button>
      <output aria-label="Graph zoom">{Math.round(camera.scale * 100)}%</output>
      <button type="button" aria-label="Zoom in" onClick={() => zoom(1.2)}><Plus size={15}/></button>
      <button type="button" onClick={() => { if (viewport.current && world.current) setCamera(frameCamera(viewport.current, world.current, true)) }}><Focus size={14}/>Fit</button>
    </div>
    {result && <p className="graph-legend muted" data-graph-ui>Source edges: <span className="good-text">Supporting</span> · <span className="bad-text">Conflicting</span> · <span className="warn-text">Ambiguous</span> · Gray: unclassified</p>}
  </section>
}

function zoomAround(camera: Camera, factor: number, x: number, y: number): Camera {
  const scale = Math.round(Math.min(2, Math.max(.1, camera.scale * factor)) * 1000) / 1000
  const ratio = scale / camera.scale
  return { scale, x: x - (x - camera.x) * ratio, y: y - (y - camera.y) * ratio }
}

function frameCamera(canvas: HTMLElement, layout: HTMLElement, fit: boolean): Camera {
  const availableWidth = Math.max(1, canvas.clientWidth - 32)
  const availableHeight = Math.max(1, canvas.clientHeight - 112)
  const scale = Math.min(1, availableWidth / layout.offsetWidth, fit ? availableHeight / layout.offsetHeight : 1)
  return {
    scale,
    x: (canvas.clientWidth - layout.offsetWidth * scale) / 2,
    y: 54 + Math.max(0, (availableHeight - layout.offsetHeight * scale) / 2),
  }
}
