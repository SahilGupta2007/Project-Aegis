import type { Evidence } from './types'

export function passagePresentation(evidence: Evidence) {
  switch (evidence.passage_classification) {
    case 'supporting': return { label: 'Supporting', tone: 'good' }
    case 'conflicting': return { label: 'Conflicting', tone: 'bad' }
    case 'ambiguous': return { label: 'Ambiguous', tone: 'warn' }
    default: return { label: 'Unclassified', tone: 'idle' }
  }
}
