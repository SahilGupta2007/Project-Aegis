import type { Claim } from './types'

interface Span { start: number; end: number; claimIndex: number }

function words(text: string) {
  return Array.from(text.matchAll(/\d+(?:[.,]\d+)+|[\p{L}\p{N}\p{M}]+/gu), match => ({
    text: match[0].normalize('NFKC').toLowerCase(),
    start: match.index,
    end: match.index + match[0].length,
  }))
}

// Use unique ordered token matches and preserve original answer offsets.
// Ambiguous wording stays selectable through the claim strip.
export function inlineClaimSpans(answer: string, claims: Claim[]): Span[] {
  const answerWords = words(answer)
  const spans: Span[] = []
  claims.forEach((claim, claimIndex) => {
    for (const phrase of [claim.text, claim.source_quote]) {
      if (!phrase) continue
      const tokens = words(phrase).map(word => word.text)
      if (!tokens.length) continue
      const matches: Span[] = []
      for (let i = 0; i <= answerWords.length - tokens.length; i++) {
        if (!tokens.every((token, j) => answerWords[i + j].text === token)) continue
        matches.push({ start: answerWords[i].start, end: answerWords[i + tokens.length - 1].end, claimIndex })
      }
      if (matches.length !== 1) continue
      const match = matches[0]
      // Keep punctuation inside the inline highlight, before its claim marker.
      match.end += answer.slice(match.end).match(/^[.!?,;:]+/)?.[0].length ?? 0
      if (spans.some(span => span.start < match.end && match.start < span.end)) continue
      spans.push(match)
      break
    }
  })
  return spans.sort((a, b) => a.start - b.start)
}
