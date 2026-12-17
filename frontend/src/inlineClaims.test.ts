import { describe, expect, it } from 'vitest'
import type { Claim } from './types'
import { inlineClaimSpans } from './inlineClaims'

const claim = (text: string, source_quote?: string) => ({ text, source_quote } as Claim)

describe('inline answer mapping', () => {
  it('maps normalized wording without rewriting the original answer', () => {
    const answer = 'Note: THE tower opened — in 1889.\nA new paragraph.'
    const [span] = inlineClaimSpans(answer, [claim('The tower opened in 1889.')])
    expect(answer.slice(span.start, span.end)).toBe('THE tower opened — in 1889.')
  })

  it('uses a grounded answer quote for a contextualized response', () => {
    expect(inlineClaimSpans('1889.', [claim('The Eiffel Tower opened in 1889.', '1889')]))
      .toEqual([{ start: 0, end: 5, claimIndex: 0 }])
  })

  it('distinguishes decimal values from ranges', () => {
    expect(inlineClaimSpans('The estimate is 3–5.', [claim('The estimate is 3.5.')])).toEqual([])
  })

  it('leaves paraphrases, repeated text, and competing spans to the claim strip', () => {
    const answer = 'The tower opened in 1889. Paris hosted the event. Paris hosted the event.'
    const claims = [
      claim('The tower opened in 1889.'), claim('The building was inaugurated.'),
      claim('Paris hosted the event.'), claim('Tower opened'),
    ]
    expect(inlineClaimSpans(answer, claims).map(span => span.claimIndex)).toEqual([0])
  })
})
