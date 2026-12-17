// Presentation of explicit backend reasons only; never infer an explanation from a score.
const nliReasons: Record<string, [string, string]> = {
  no_evidence: ['EVIDENCE_NOT_FOUND', 'No evidence passages were available for verification.'],
  embedding_unavailable: ['PROVIDER_UNAVAILABLE', 'The embedding provider was unavailable; relevance could not be established.'],
  all_evidence_rejected: ['EVIDENCE_NOT_DECISIVE', 'No retrieved passage passed evidence selection.'],
  no_decisive_usable_evidence: ['EVIDENCE_NOT_DECISIVE', 'The experimental policy found no decisive usable evidence.'],
  incomplete_inference: ['VERIFICATION_INCOMPLETE', 'Inference was incomplete. Inspect the recorded errors; no decision was fabricated.'],
  conflicting_evidence: ['EVIDENCE_CONFLICT', 'The policy found competing support and contradiction signals and abstained.'],
  hedged_or_conditional_source: ['EVIDENCE_NOT_DECISIVE', 'The existing uncertainty safeguard requested review of qualified claim or evidence text.'],
  extraction_uncertain: ['INPUT_UNSUPPORTED', 'Claim extraction was uncertain; experimental claims require review.'],
  decisive_entailment: ['EXPERIMENTAL_ENTAILMENT', 'The local NLI policy returned support for selected evidence. This is an uncalibrated model finding, not proof of truth.'],
  decisive_contradiction: ['EXPERIMENTAL_CONTRADICTION', 'The local NLI policy returned a contradiction finding for selected evidence. It has no production BLOCK authority.'],
}

export function verificationReason(method: 'structured' | 'local_nli', status: string, reason?: string) {
  if (method === 'local_nli' && reason && nliReasons[reason]) return nliReasons[reason]
  if (method === 'structured') {
    if (status === 'STRUCTURED_ERROR') return ['PROVIDER_UNAVAILABLE', 'The structured provider failed. No factual conclusion was established.']
    if (status === 'STRUCTURED_UNSUPPORTED_RELATION') return ['RELATION_UNSUPPORTED', 'This claim is outside the structured parser’s supported relation patterns.']
    if (reason === 'Subject unresolved or ambiguous; no fuzzy entity choice was made.' || reason === 'Object unresolved or ambiguous.') return ['ENTITY_AMBIGUOUS', 'An entity could not be uniquely resolved; no automatic guess was made.']
    if (reason === 'Required property/value not established. Other listed values are not a closed-world proof of contradiction.') return ['STATEMENT_MISSING', 'The applicable structured statements did not establish this property/value. Missing or different values are not proof of falsity.']
    if (reason === 'Unknown, qualified, or conflicting statements require review.') return ['EVIDENCE_NOT_DECISIVE', 'Available statements were unknown, qualified or conflicting. The recorded metadata does not establish a narrower reason.']
    if (reason === 'An applicable Wikidata statement matches the exact entity IDs or opening date precision.') return ['STRUCTURED_STATEMENT_MATCH', 'Supported by an applicable Wikidata statement. References may be absent and have not been independently checked.']
    if (reason === 'An applicable exact property/value statement contradicts the negated claim.') return ['EXPLICIT_STATEMENT_CONFLICT', 'An applicable positive statement conflicts with this claim’s explicit negation.']
    if (reason === 'An applicable explicit no-value statement addresses this property.') return ['EXPLICIT_NO_VALUE', 'An explicit applicable no-value statement addresses this relation; omission alone was not used.']
    if (reason === 'past_without_year' || reason === 'hedged_claim' || reason === 'Extraction uncertainty requires review.') return ['INPUT_UNSUPPORTED', 'The recorded temporal, hedging or extraction uncertainty requires review.']
  }
  return ['REASON_UNAVAILABLE', 'Reason unavailable. No explanation has been inferred from a numerical score.']
}

export function structuredFinding(status: string) {
  return ({
    STRUCTURED_SUPPORTED: 'EXPERIMENTAL SUPPORT FROM STRUCTURED DATA',
    STRUCTURED_CONTRADICTED: 'EXPERIMENTAL STRUCTURED CONTRADICTION',
    STRUCTURED_INSUFFICIENT: 'INSUFFICIENT STRUCTURED EVIDENCE',
    STRUCTURED_UNSUPPORTED_RELATION: 'UNSUPPORTED VERIFICATION RELATION',
    STRUCTURED_ERROR: 'STRUCTURED PROVIDER ERROR',
  } as Record<string, string>)[status] ?? 'STRUCTURED RESULT UNAVAILABLE'
}
