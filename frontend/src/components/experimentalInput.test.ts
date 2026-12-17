import { describe, expect, it } from 'vitest'
import { sameExperimentalInput } from './experimentalInput'

const submitted = { prompt: 'When did the tower open?', strategy: 'baseline' as const }

describe('experimental result attribution', () => {
  it('accepts only the exact submitted question and retrieval strategy', () => {
    expect(sameExperimentalInput(submitted, submitted)).toBe(true)
    expect(sameExperimentalInput(submitted, { ...submitted, prompt: 'Who wrote the novel?' })).toBe(false)
    expect(sameExperimentalInput(submitted, { ...submitted, strategy: 'candidate_v1' })).toBe(false)
  })

  it('rejects a response arriving after the question was edited', () => {
    const inFlightResponseInput = submitted
    const currentInput = { ...submitted, prompt: 'What year did the war end?' }
    expect(sameExperimentalInput(inFlightResponseInput, currentInput)).toBe(false)
  })
})
