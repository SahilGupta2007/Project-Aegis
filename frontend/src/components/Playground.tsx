import { Play, Settings2 } from 'lucide-react'

interface Props {
  prompt: string; setPrompt: (s: string) => void; threshold: number;
  setThreshold: (n: number) => void; loading: boolean; onRun: () => void; localVerifier?: boolean;
}

export function Playground({ prompt, setPrompt, threshold, setThreshold, loading, onRun, localVerifier }: Props) {
  return <form className="command-form" onSubmit={event => { event.preventDefault(); onRun() }}>
    <div className="command-input">
      <label htmlFor="prompt" className="sr-only">What would you like to verify?</label>
      <textarea id="prompt" value={prompt} onChange={event => setPrompt(event.target.value)} maxLength={6000}
        placeholder="Ask a factual question…" rows={1} disabled={loading} onKeyDown={event => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault()
            onRun()
          }
        }}/>
    </div>
    <details className="command-popover threshold-popover">
      <summary aria-label="Inspection settings"><Settings2 size={15}/></summary>
      <div className="popover-panel glass">
        <label htmlFor="threshold">Threshold <strong className="mono">{threshold.toFixed(2)}</strong></label>
        <input id="threshold" type="range" min="0" max="1" step="0.01" value={threshold} disabled={loading} onChange={event => setThreshold(Number(event.target.value))}/>
        <p className="muted">{localVerifier ? 'Local ONNX contradiction gate: 0.98. Raising this setting above the gate can restrict blocking.' : 'Controls blocking of decisively contradicted claims.'}</p>
      </div>
    </details>
    <button className="primary" disabled={loading || !prompt.trim()} type="submit"><Play size={13}/>{loading ? 'Inspecting…' : 'Inspect'}</button>
  </form>
}
