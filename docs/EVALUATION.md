# Evaluation record

These are claim-verification and extraction experiments, not general hallucination-detection accuracy. Selected aggregate reports, metrics, metadata, and the trusted frozen Model A are published under `backend/benchmark_results/`. Raw predictions/audit rows and full datasets/caches remain local and excluded from Git. The release pass does not rewrite labels, model bytes, features, thresholds, or sample IDs.

## Claim extraction

The [FEVERFact research-author release](https://github.com/aic-factcheck/claim_extraction), revision `aa994ea19cad46698b3a3216e64eddc74e4c68a7`, test split, supplied a fixed 200-example sample, seed 42. Its inspected repository stated no dataset license, so raw examples, gold claims, predictions, and the assistant-audit worksheet are local, not redistributed. The published aggregate metrics contain no FEVERFact text. The same examples, gold annotations, lightweight one-to-one lexical matcher, and metric definitions were used throughout. Counts/overlap are proxies: one coarse gold claim can differ from a faithful finer-grained decomposition. Lexical F1 is not semantic equivalence. No neural/LLM judge was used for automated matching.

| Automated metric | Baseline | V1 safety | V2 context-aware |
| --- | ---: | ---: | ---: |
| Lexical precision | 39.32% | 42.65% | 42.32% |
| Lexical recall | 39.17% | 30.87% | 26.46% |
| Lexical F1 | 39.25% | 35.82% | 32.56% |
| Over-extraction | 36.5% | 24.0% | 14.5% |
| Under-extraction | 42.0% | 57.0% | 65.0% |
| Zero claims | 0.5% | 20.0% | 7.5% |
| Structured-output failure | 0% | 34.0% | 8.5% |
| Final extraction failure | 0% | 19.0% | 6.5% |

The deterministic 40-example side-by-side worksheet was completed through an **assistant qualitative audit**, not independent human annotation. No independent validation or inter-rater agreement is claimed. Its descriptive judgments should not be extrapolated to a population or treated as statistical superiority.

| Assistant qualitative rating | Baseline | V1 | V2 |
| --- | ---: | ---: | ---: |
| Faithfulness PASS | 97.5% | 92.5% | 97.5% |
| Useful coverage (COMPLETE + PARTIAL) | 100% | 85% | 92.5% |
| Complete coverage | 92.5% | 67.5% | 52.5% |
| Atomicity PASS | 90% | See saved audit | 72.5% |
| Overall ACCEPTABLE | 90% | 55% | 37.5% |

Decision: preserve Baseline-style STANDARD decomposition for self-contained responses, retain only V2's narrow prompt-aware CONTEXTUAL path for elliptical answers. For example prompt `When did the Eiffel Tower open?` + answer `1889` supplies the entity/relation and value without adding background knowledge. Ambiguity or grounding uncertainty requires REVIEW. The hybrid architecture is frozen; no general V3 was created. Frozen experiment summaries and audit labels remain separate evidence, not rerated release outputs.

## SciFact

Rule evaluation used supplied evidence, not end-to-end retrieval. Its previously inspected 150-case development comparison had accuracy 38.67%, macro F1 26.49%, support recall 16%, contradiction recall 0%, and insufficient-evidence recall 100%.

The [SciFact research release](https://github.com/allenai/scifact) supplies the benchmark data; download provenance is fixed in `backend/benchmarks/scifact.py`. The frozen learned experiment completed 809/809 training feature records. Remote BGE relevance and binary BART support, lexical/deterministic signals, and aggregate features feed a small multiclass logistic regression. The operating point was selected from training/CV predictions, not the already inspected 150-case dev subset. Model A abstains raw contradiction scores below 0.70 to insufficient evidence. Scores are explicitly uncalibrated; calibration did not justify replacement. Model B remained experimental due to excessive false contradictions.

| Selected Model A | Training-fold estimate | Inspected dev comparison |
| --- | ---: | ---: |
| Macro F1 | 65.67% | 64.80% |
| Support recall | 68.98% | 80.00% |
| Contradiction recall | 38.73% | 28.00% |
| False contradiction | 4.56% | 4.00% |
| False support | 11.53% | 4.00% |
| Insufficient output | 53.03% | 58.67% |

Selected training-fold contradiction precision was 69.79%. Fold estimates follow training/threshold selection and can be optimistic; the inspected dev sample is a development comparison, not an unbiased final test. See saved `scifact_final_verifier/final_report.md`, CV/threshold/ablation artifacts, and metadata for full provenance.

## FEVER cross-domain transfer

The [official FEVER release](https://fever.ai/dataset/fever.html) provides the 2018 labeled shared-task development split of 19,998 claims, evenly split SUPPORTS / REFUTES / NOT ENOUGH INFO. Seed 42 selected 100 of each. The released June 2017 Wikipedia sentence archive reconstructed annotated evidence; no live Wikimedia retrieval, Groq generation, or claim extraction was involved. For each verifiable claim, the shortest complete gold evidence set was chosen, release-order tie breaking; alternative sets were not mixed. Model A, features, remote models, and 0.70 threshold remained frozen. This was evaluation only, not FEVER training or tuning.

**A: gold-evidence transfer** is the primary test: 100 supports + 100 refutes, with all three prediction classes allowed. Macro scores average the two gold classes; abstention counts as a miss.

| Metric | Model A | Rules on identical evidence |
| --- | ---: | ---: |
| Accuracy | 53.00% | 16.50% |
| Macro precision / recall / F1 | 90.36% / 53.00% / 59.67% | 44.59% / 16.50% / 24.09% |
| Support precision / recall | 90.72% / 88.00% | 89.19% / 33.00% |
| Contradiction precision / recall | 90.00% / 18.00% | 0% / 0% |
| False contradiction | 2.00% | 0% |
| False support | 9.00% | 4.00% |
| Abstention on gold evidence | 41.50% | 81.50% |

Model A confusion rows [supported, contradicted, insufficient]: SUPPORTS [88, 2, 10]; REFUTES [9, 18, 73]. Of 73 missed contradictions abstained to insufficient, 30 were raw contradictions below threshold and 43 raw insufficient predictions. This is diagnostic, not grounds to tune that frozen threshold.

**B: three-class gold-evidence/absence diagnostic** adds 100 NEI claims with no annotated evidence. Absence policy returns insufficient without learned inference. Accuracy 68.67%, macro F1 63.34%, NEI recall 100% **by policy**. This is not a retrieval benchmark or proof of learned NEI generalization. Its apparent lower false-decision rates use larger denominators, not different predictions.

SciFact full-context training evidence and FEVER chosen gold sentences differ in length/content/class conditions; F1 is not a controlled domain-shift estimate. Claim/evidence mean characters changed from 88.59/425.40 to 48.24/166.90; embedding similarity 0.809 to 0.743; lexical overlap 0.419 to 0.588. Length-related coefficients raise shortcut concerns but do not prove causality. Contradiction recall dropping to 18% is a practical transfer limitation.

Final decision: **Model A is domain-sensitive; keep shadow-only.** Aggregate reports, provider accounting, and distributions are published in `fever_cross_domain/`; text-bearing error samples and raw predictions remain local.

## Scope and evidence limitations

All benchmark labels are dataset-specific. Supplied gold evidence bypasses retrieval and differs from live requests. Assistant qualitative labels are not independent human evaluation. Agreement between rules and shadow is not accuracy. Release mock tests validate software invariants, not factual performance. No claim of production correctness, universal truth, calibrated probabilities, or cross-domain robustness is warranted.
