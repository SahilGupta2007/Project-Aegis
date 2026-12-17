export type ExperimentalInput = { prompt: string; strategy: 'baseline' | 'candidate_v1' }

export function sameExperimentalInput(a: ExperimentalInput, b: ExperimentalInput): boolean {
  return a.prompt === b.prompt && a.strategy === b.strategy
}
