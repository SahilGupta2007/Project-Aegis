import { verificationReason } from './verificationReasons'

export function VerificationExplanation({ method, status, reason }: { method: 'structured' | 'local_nli'; status: string; reason?: string }) {
  const [category, explanation] = verificationReason(method, status, reason)
  return <div className="verification-explanation">
    <span className="tag">{category === 'STRUCTURED_STATEMENT_MATCH' ? 'Statement match' : category === 'RELATION_UNSUPPORTED' ? 'Relation unsupported' : category.replaceAll('_', ' ').toLowerCase()}</span><p>{explanation}</p>
    {reason && <details className="technical"><summary>Recorded backend reason</summary><p>{reason}</p></details>}
  </div>
}
