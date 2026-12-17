# TextExtracts isolation and abstention diagnosis

This is a development-only comparison of the same 36 fixed, assistant-authored source-grounded reference cases used in `retrieval_improvement`. The nine development cases were examined before the 27 held-out cases. All three arms retain the same Cloudflare model and mean pooling, three-passage evidence budget, frozen ONNX weights, NLI thresholds (entailment 0.60, contradiction 0.98, lexical relevance 0.30), and existing uncertainty guard. No production endpoint or rule verdict uses the corrected retriever.

## Controlled arms

| Arm | Search | TextExtracts | Passage selection | Policy |
| --- | --- | --- | --- | --- |
| A: baseline | Original single query, top three pages | Original `exchars=6000`, `exlimit=3` request | Original top two lexical sentences per returned page, then BGE | Original |
| B: corrected extract | Same search results and page order as A | Individually fetch all three pages with `exlimit=1`, no `exchars` or `exintro` | Exactly the same `passages()`, six-passage cap, BGE ordering as A | Original |
| C: candidate v1 | Two deterministic queries, top two prioritized pages | Individual full extracts | Adjacent context plus subject/relation eligibility and BGE | Original |

The official [MediaWiki TextExtracts API](https://www.mediawiki.org/wiki/Extension:TextExtracts#API) documents `exchars` 1–1,200 and says multiple extracts require `exintro`. Previously captured live responses warned that the old request was reduced to one approximately 1,200-character page. B uses supported parameters and at most four Wikipedia requests per cold claim. It keeps the original title, source URL, and passage text; revision identifiers are available in the ignored raw-response cache. Its text normalization and two-sentence pruning are deliberately unchanged from A. It does not concatenate unrelated articles or create evidence text. A and C are replayed from the historical 72 predictions; B is a new run in separate files. Frozen historical artifacts are untouched.

The reference-article and relation-signature columns below are **title/regex proxies**, not semantic evidence adjudication. The labels are assistant-authored expectations; this small clustered set does not establish population-wide accuracy. The nine review expectations mean that the cited source did not establish a hard conclusion, not that the proposition is universally unknowable.

## Development (nine cases)

| Metric | A | B | C |
| --- | ---: | ---: | ---: |
| Reference article in search | 5/9 | 5/9 | 8/9 |
| Selected relation-signature hit, decisive cases | 2/7 | 4/7 | 5/7 |
| Support recall | 2/5 | 3/5 | 1/5 |
| Contradiction recall | 1/2 | 2/2 | 0/2 |
| False contradiction | 0/7 | **1/7** | 0/7 |
| False support | 0/4 | 0/4 | 0/4 |
| Insufficient-evidence output | 6/9 | 3/9 | 8/9 |

B's new false contradiction is `d09`: the claim names the Eiffel Tower's alleged aquarium, but unchanged search returned Tokyo Tower, CN Tower and Tokyo Skytree. The CN Tower passage mentions the nearby Ripley's Aquarium; ONNX contradiction score was 0.981. Another unrelated tower scored 0.970. Neither establishes a contradiction about the Eiffel Tower. This is a search/attribution and model-use error exposed by the fuller extracts.

## Held-out comparison (27 cases)

| Metric | A | B | C |
| --- | ---: | ---: | ---: |
| Reference article in search | 19/27 | 19/27 | 27/27 |
| Selected relation-signature hit, decisive cases | 7/18 | 9/18 | 13/18 |
| Reference-signature hit in candidate pool | 7/18 | 9/18 | 15/18 |
| Support recall | 5/9 (55.6%) | 5/9 (55.6%) | 4/9 (44.4%) |
| Contradiction recall | 2/9 (22.2%) | 4/9 (44.4%) | 2/9 (22.2%) |
| False contradiction | 1/18 (5.6%) | 1/18 (5.6%) | 0/18 |
| False support | 1/18 (5.6%) | 1/18 (5.6%) | 0/18 |
| Insufficient-evidence output | 18/27 (66.7%) | 16/27 (59.3%) | 21/27 (77.8%) |
| Median candidate passages | 2 | 6 | 24 |

Across all 36, false contradictions are 1/25 for A, **2/25 for B**, and 0/25 for C. B's all-case support recall is 8/14, versus A 7/14 and C 5/14; all-case contradiction recall is 6/11 versus 3/11 and 2/11. B reduces abstention to 19/36, versus A 24/36 and C 29/36. The extra decisive outputs include the unrelated-tower error, so the lower abstention rate is not by itself a safety gain.

On B's *same six-passage pools*, applying C's deterministic selection offline retains 7/18 held-out relation-signature hits, versus B's 9/18. This replay issues no provider requests and measures selection coverage only, not the resulting verdict. C's 13/18 selected signatures require its expanded search/article/context pool; its ranking rule alone does not explain the gain and can omit useful evidence. The reference-signature heuristic cannot determine full semantic evidence recall.

## Five original questions and stage attribution

These fixed-claim results come from the same reference cases, not a new Groq generation run. A/B/C are the experimental statuses for each case.

| Claim | A | B | C | Observed stage |
| --- | --- | --- | --- | --- |
| Eiffel Tower opened in 1889 | REVIEW | SUPPORTED | REVIEW | A: one short engineer biography plus an incidental `after` triggered the guard. B: replica/completion passages led ONNX to infer opening; those passages do not explicitly establish the opening date. C: Six Flags Eiffel replica produced raw contradiction 0.998, while an incidental `until` caused abstention. Neither B's support nor C's raw contradiction is strong source attribution. |
| Fleming discovered penicillin in 1928 | REVIEW | REVIEW | SUPPORTED | A: discovery context absent. B: explicit Penicillin-page support (entailment 0.996) conflicts with an unrelated 1929 naming/property sentence (contradiction 0.987). C: a contiguous Fleming discovery context supports the claim (0.993). |
| No human has walked on Mars | REVIEW | REVIEW | REVIEW | A: proposed settlement passages yielded misleading contradiction; qualifier guard stopped it. B: an explicit “no person has attempted” sentence supports the claim (0.916), but proposed-future passages also gave contradiction above 0.98, so conflict causes review. C: selected future missions are not decisive; abstention remains appropriate. |
| World War II ended in 1945 | SUPPORTED | SUPPORTED | REVIEW | A/B: real 1945 evidence. C: two clear 1945 end passages score entailment about 0.99, but an `after` in another selected passage triggers the broad guard. This C abstention is unnecessarily conservative. |
| Jane Austen wrote Pride and Prejudice | SUPPORTED | SUPPORTED | REVIEW | A/B: explicit author evidence. C: author evidence scores about 0.95–0.97, but `before`/`until` about Austen's publication age cause the broad guard to abstain. This C abstention is unnecessarily conservative. |

`h01` Rosetta Stone illustrates a different failure: A contradicts discovery in 1799 using the ancient 196 BC inscription date; B contradicts using an unrelated software acquisition in 2021. C retrieves the correct discovery sentence (entailment 0.997), then abstains because another passage contains incidental `after`. `h05` three octopus hearts remains REVIEW under B/C despite a valid three-heart sentence because the model also treats a two-*branchial*-heart sentence as a contradiction of three total hearts. `h13` Sydney is a dangerous false support: A/B accept “capital of **New South Wales** ... in Australia” as support for “capital of **Australia**.” C's raw support signal persists, but an unrelated `would` elsewhere leads to review. These are model/attribution errors, not losses in Wikipedia extraction.

## Guard-scoping diagnostic (not adopted)

A narrow offline proposal considered retaining a support verdict when the claim is unhedged, the original policy returned SUPPORT, and at least one above-threshold supporting passage contains no qualifier. Contradiction handling was left unchanged. On the nine development cases this would recover `d04` WWII and `d05` Austen without an observed false decisive output. Applied **once** to the held-out candidate predictions, it would recover `h01`, `h06`, and `h07`, but also change `h13` Sydney from REVIEW to the known false SUPPORT. The proposal is therefore rejected; no guard code or threshold changed. The existing broad guard is unnecessarily conservative for WWII, Austen, Rosetta and some other supported cases, yet currently prevents at least one false support. Mars future/proposal and genuine model conflicts remain legitimate reasons to review. A word's scope cannot safely be decided from its presence alone.

## Provider and performance accounting

B's 36 new cases used **51 Wikipedia requests** and **32 Cloudflare embedding requests**, with 91 Wikipedia response-cache hits, 122 cached embedding texts, 80 new local ONNX pairs and 28 local pair-cache hits. No Groq or Hugging Face hosted inference was called. No 429, 402, provider failure, or quota event occurred. Cold request ceilings are two Wikipedia calls for A and four for B/C. The historical A/C runs had respectively 52/61 Wikipedia and 36/33 Cloudflare requests across all 36; these are separate sessions with different cache warmth and must not be treated as normalized provider cost.

Held-out median/p95 total latency (milliseconds): A 1,253/1,725; B 995/2,943; C 1,210/2,562. The B median benefits from cache reuse and cannot establish that B is faster when cold. Its slower tail reflects fetching and evaluating more text. B's observed process peak was 462,311,424 bytes (441 MiB), below the 1 GiB local target. This is a process observation, not a separate incremental-memory estimate or a 512 MiB hosting guarantee. ONNX concurrency and model settings were unchanged; CPU utilization was not instrumented.

## Decision

**NO-GO for adopting the corrected extraction arm as a default or as a promoted experimental strategy.** It proves that the TextExtracts API misuse loses source material, and it gives a reproducible, standards-compliant diagnostic correction. It does not demonstrate the requested safety condition: an unrelated-tower false contradiction appears in development, and the held-out state/national-capital false support remains. C finds the most relevant articles but loses useful decisions under the unchanged policy. The guard-scoping proposal also fails the held-out safety check. Keep baseline as the default, leave C opt-in for diagnostics, and stop this line of policy changes under the current reference set. A future separately labeled passage-attribution study would need direct source-to-claim semantic review before production consideration.

Raw per-case predictions, public Wikipedia response cache, and sanitized request events stay ignored locally. The new retriever is reachable only through the isolated benchmark script. Historical benchmark artifacts, production route, frozen weights, and thresholds were not edited. No commit, push, or deployment was performed.
