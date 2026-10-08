# Frozen SciFact Model A on FEVER

## Source and protocol

The [official FEVER 2018 release](https://fever.ai/dataset/fever.html) supplied `shared_task_dev.jsonl` and the released June 2017 Wikipedia sentence archive. The labeled shared-task development split has 19,998 claims: 6,666 `SUPPORTS`, 6,666 `REFUTES`, and 6,666 `NOT ENOUGH INFO`. The released claim file and article archive match their published MD5 checksums (`4eecc1018b3d2bd46089ca36d886f439` and `ed8bfd894a2c47045dca61f0c8dc4c07`). The download's last-modified header was February 24, 2022; the archived dataset is also [listed as FEVER v1](https://zenodo.org/records/4925954). The [release license](https://fever.ai/download/fever/license.html) points to the applicable Wikipedia article terms, with CC BY-SA 3.0 as its fallback.

Each claim has an ID, label, text, and a list of complete evidence sets. Each evidence pointer contains annotation ID, evidence ID, page ID, and sentence index. The annotation/evidence IDs are internal; page and sentence IDs reconstruct the released text. NEI pointers contain null page and sentence fields. The explicit mapping is `SUPPORTS`→`SUPPORTED`, `REFUTES`→`CONTRADICTED`, `NOT ENOUGH INFO`→`INSUFFICIENT_EVIDENCE`.

Seed 42 selected 100 claims per class from the full labeled development split. The exact 300 IDs are frozen in `sample.json` (SHA256 `d608a2faeb730475a16276366b158d26a15f5d15138642ba56b16c284288377b`). The 30-case smoke used the first ten selected claims of each class; the main run resumed those rows. For each verifiable claim, the shortest **complete** annotated evidence set was chosen; ties preserve release order. This keeps alternative annotation sets separate. Of the selected 200 verifiable claims, 189 use one gold sentence and 11 use two. No set exceeded the unchanged three-passage production limit. One page title required Unicode normalization to resolve its released sentence; the sentence text itself was not rewritten.

Existing production BGE embedding, BART binary evidence-support, deterministic checks, rule verification, frozen feature extraction, frozen feature order, and trusted Model A shadow adapter were reused. The FEVER cache is separate from SciFact and keys signals by claim, evidence, provider model, and verification mode. There were no Groq, Wikimedia, Wikidata, or live retrieval calls. Model A remained at contradiction threshold 0.70 and explicitly uncalibrated. The artifact hash remained `78fae3b363e1aa925ab7dbcdeb4b0a7870416f416c8b7d34ff8cd2a759fb58f1`.

## A: gold-evidence transfer, primary

This tests 100 SUPPORTS and 100 REFUTES claims with their released gold evidence. Model A can output all three classes. Macro precision/recall/F1 average the **two gold classes**; an insufficient-evidence prediction counts as a miss. The confusion matrix has two gold rows and three prediction columns.

| Metric | Frozen Model A | Unchanged rules on same evidence |
| --- | ---: | ---: |
| Accuracy | 53.00% | 16.50% |
| Macro precision | 90.36% | 44.59% |
| Macro recall | 53.00% | 16.50% |
| Macro F1 | 59.67% | 24.09% |
| Support precision / recall / F1 | 90.72% / 88.00% / 89.34% | 89.19% / 33.00% / 48.18% |
| Contradiction precision / recall / F1 | 90.00% / 18.00% / 30.00% | 0% / 0% / 0% |
| False contradiction rate, denominator 100 SUPPORTS | 2.00% | 0% |
| False support rate, denominator 100 REFUTES | 9.00% | 4.00% |
| Insufficient-evidence output on gold-evidence claims | 41.50% | 81.50% |

| Gold → predicted | Supported | Contradicted | Insufficient |
| --- | ---: | ---: | ---: |
| SUPPORTS (100) | 88 | 2 | 10 |
| REFUTES (100) | 9 | 18 | 73 |

Only 18/100 FEVER contradictions survived the frozen 0.70 operating point. Of the 73 contradiction→insufficient errors, 30 were raw contradiction classifications abstained by the frozen threshold and 43 were raw insufficient classifications. These are diagnostics, not a threshold-selection exercise. The rules made no contradiction predictions on this sample.

## B: three-class gold-evidence/absence diagnostic

The same 200 SUPPORTS/REFUTES predictions are combined with 100 NEI claims that have **no gold evidence**. The no-evidence operational policy returns `INSUFFICIENT_EVIDENCE` without Model A inference, matching the shadow adapter's skip behavior. Thus all 100 NEI cases are correct by construction. This is **not** a full retrieval evaluation or a measurement of learned NEI transfer.

| Metric | Model A plus absence policy | Rules plus absence policy |
| --- | ---: | ---: |
| Accuracy | 68.67% | 44.33% |
| Macro precision | 78.46% | 42.40% |
| Macro recall | 68.67% | 44.33% |
| Macro F1 | 63.34% | 34.42% |
| Support recall | 88.00% | 33.00% |
| Contradiction recall | 18.00% | 0% |
| NEI recall under absent evidence | 100% by policy | 100% by policy |
| False contradiction rate, denominator 200 non-contradictions | 1.00% | 0% |
| False support rate, denominator 200 non-supports | 4.50% | 2.00% |
| Overall insufficient-evidence output rate | 61.00% | 87.67% |

The B confusion matrix adds `NEI → insufficient: 100` to the two A rows. The all-class false-decision denominators include those 100 policy-handled NEI cases, so their rates are lower than in A even though learned decisions did not change.

## SciFact comparison

| Setting | Macro F1 | Support recall | Contradiction recall | False contradiction | False support | Insufficient output |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SciFact training-fold selected Model A | 65.67% | 68.98% | 38.73% | 4.56% | 11.53% | 53.03% |
| Previously inspected SciFact dev, selected Model A | 64.80% | 80.00% | 28.00% | 4.00% | 4.00% | 58.67% |
| FEVER A, gold SUPPORTS/REFUTES | 59.67% | 88.00% | 18.00% | 2.00% | 9.00% | 41.50% |
| FEVER B, with NEI absence policy | 63.34% | 88.00% | 18.00% | 1.00% | 4.50% | 61.00% |

These rows differ in class composition and evidence conditions. SciFact training signals used **full-context** passages, FEVER A uses a chosen gold evidence set, FEVER A averages two target classes, and FEVER B includes an easy no-evidence policy branch. Consequently macro F1 values are descriptive and not a controlled domain-shift estimate. Contradiction recall among supplied-evidence cases is the clearer warning: 38.73% on SciFact training folds, 28% on the inspected SciFact dev subset, and 18% on FEVER. The underlying SciFact training-fold model/threshold selection may make its estimate optimistic.

## Feature and error observations

| Frozen feature, mean | SciFact training/full context | FEVER A/gold evidence |
| --- | ---: | ---: |
| Claim characters / tokens | 88.59 / 9.99 | 48.24 / 5.78 |
| Evidence characters / tokens | 425.40 / 43.96 | 166.90 / 18.22 |
| Claim / evidence numeric counts | 0.25 / 2.24 | 0.24 / 1.44 |
| Maximum lexical overlap | 0.419 | 0.588 |
| Maximum embedding similarity | 0.809 | 0.743 |
| Maximum BART support score | 0.490 | 0.466 |

The different evidence regimes contribute to these distributions. Frozen standardized coefficients include large associations for claim length and evidence aggregation (`feature_importance.json` in the SciFact final-verifier directory). Shorter FEVER claims/evidence and changed signal distributions are consistent with possible shortcut sensitivity, but do not establish its cause.

Error groups: 73 missed contradictions output insufficient, 10 supports output insufficient, 9 false supports, and 2 false contradictions. The missed-contradiction group had mean lexical overlap 0.486 and embedding similarity 0.688, versus 0.754 and 0.775 for correctly recognized contradictions. Both groups had very low mean BART support scores (~0.009); low BART support alone did not consistently induce contradiction. False supports had mean BART support 0.651. Strict deterministic conflict was absent on all 200 cases. The two false contradictions have very low BART support despite FEVER SUPPORTS labels; their saved examples show close wording/typos that merit human review. These are associations, not explanations or new ground-truth labels.

The deterministic review sample in `error_analysis_sample.md` leaves manual-category fields blank. Heuristic category signals across 94 errors include 6 possible date/number differences, 5 possible entity differences, 1 possible negation difference, and 8 multi-sentence evidence cases; categories can overlap. Another 74 errors lacked one of these specific heuristic clues. No LLM judge or mass semantic labeling was used.

## Provider usage and latency

The completed run made 200 remote embedding attempts and 228 remote BART attempts (428 total). It recorded 2 embedding cache hits, no verifier cache hits, 17 BART timeouts, 15 retry requests, 0 HTTP 429, and 0 HTTP 402. Two timeout stops required clean resumes; all 300 examples ultimately completed. Transient retry sleep totaled 36 seconds. No rate-limit wait was needed. Successful remote attempts were 200 embeddings and 211 BART verifications; 11 examples had a second evidence sentence. These are attempt counts, not monetary costs.

| A latency, ms | p50 | p90 | p95 |
| --- | ---: | ---: | ---: |
| Embedding stage | 1,324 | 1,354 | 1,368 |
| BART stage | 1,435 | 8,896 | 24,436 |
| Local feature/rule construction | 0.922 | 1.226 | 1.383 |
| Local Model A inference | 1.771 | 2.503 | 2.791 |
| Total per verifiable example | 2,776 | 10,218 | 25,756 |

The BART and total tails include slow responses and retries. No exact monetary charge is reported because free-provider billing information was unavailable.

## Decision

**B. Model A is domain-sensitive; keep shadow-only.** It transfers support recognition reasonably on supplied FEVER gold evidence and keeps the false contradiction rate low at the frozen operating point. Contradiction recall of 18% and 73% contradiction→insufficient outputs make it too weak to control production decisions. FEVER B's aggregate score mainly adds the no-evidence policy branch and does not repair that limitation. No Model A weights, features, calibration, or threshold changed; production rules remain authoritative.

Next Project Aegis step: review the fixed FEVER error sample and design a separate, preregistered cross-domain improvement experiment if contradiction coverage is important. Keep the current model observational in live requests and do not tune it on these FEVER results.
