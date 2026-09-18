import { ArrowUpRight, LoaderCircle, Play, Terminal } from 'lucide-react'

const examples = [
  ['Everyday claims', 'What happens if you smash a mirror?'],
  ['Space exploration', 'Who was the first person to walk on Mars?'],
  ['Historical facts', 'In what year did the Eiffel Tower open?'],
]
interface Props {
  prompt: string; setPrompt: (s: string) => void; threshold: number;
  setThreshold: (n: number) => void; loading: boolean; onRun: () => void;
}
export function Playground({ prompt, setPrompt, threshold, setThreshold, loading, onRun }: Props) {
  return <section className="card playground">
    <div className="card-heading"><h2><Terminal size={18} />Inference playground</h2><span className="eyebrow">01 / INPUT</span></div>
    <form onSubmit={e => { e.preventDefault(); onRun() }}>
      <label htmlFor="prompt">What would you like to verify?</label>
      <textarea id="prompt" value={prompt} onChange={e => setPrompt(e.target.value)} maxLength={6000}
        placeholder="Ask a factual question. Aegis will inspect the answer, claim by claim." rows={6} disabled={loading} />
      <div className="input-footer"><span>One answer. Independently retrieved evidence.</span><span>{prompt.length.toLocaleString()} / 6,000</span></div>
      <div className="examples">{examples.map(([label, text]) => <button type="button" disabled={loading} title={text} key={label} onClick={() => setPrompt(text)}>{label}<ArrowUpRight size={13} /></button>)}</div>
      <div className="threshold"><label htmlFor="threshold">Contradiction threshold <strong>{threshold.toFixed(2)}</strong></label>
        <input id="threshold" type="range" min="0" max="1" step="0.01" value={threshold} disabled={loading} onChange={e => setThreshold(Number(e.target.value))} />
        <div className="input-footer"><span>More sensitive</span><span>More conservative</span></div>
        <p>Controls blocking of decisively contradicted claims. Missing evidence always requires review.</p>
      </div>
      <button className="primary" disabled={loading || !prompt.trim()} type="submit">{loading ? <LoaderCircle className="spin" size={17} /> : <Play size={15} fill="currentColor" />}{loading ? 'Retrieving and verifying…' : 'Run inspection'}</button>
      {loading && <p className="loading-note" role="status">Calling external providers. Latency includes inference, retrieval, and possible cold starts.</p>}
    </form>
  </section>
}
