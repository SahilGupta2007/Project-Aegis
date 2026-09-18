import { CheckCircle2, CircleHelp, ShieldX } from 'lucide-react'
import type { ClaimStatus, Verdict } from '../types'

export function Status({ value }: { value: Verdict | ClaimStatus }) {
  const kind = value === 'PASS' || value === 'SUPPORTED' ? 'good' : value === 'BLOCK' || value === 'CONTRADICTED' ? 'bad' : 'warn'
  const Icon = kind === 'good' ? CheckCircle2 : kind === 'bad' ? ShieldX : CircleHelp
  return <span className={`status ${kind}`}><Icon size={14} />{value.replaceAll('_', ' ')}</span>
}
