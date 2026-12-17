# Local quantized ONNX NLI experiment

Decision: GO for a separate opt-in development diagnostic; NO-GO for replacing the production BART/rule path. Production decisions remain unchanged.

Model `cross-encoder/nli-deberta-v3-xsmall`, revision `a150876415327c80daeff35ca6f68f5ed8cf5c24`, file `onnx/model_quint8_avx2.onnx` (87,377,068 bytes). Config validates class order contradiction / entailment / neutral, maximum 512 tokens. Apache-2.0 is declared by the pinned official model card. See app/local_nli_manifest.json for every file SHA-256.

The official pretrained model uses SNLI/MultiNLI. No model was trained, fine-tuned, or calibrated here. Evidence is the premise and claim is the hypothesis. Stable softmax yields uncalibrated scores. The experiment rejects pairs above 256 total tokens, never truncates, and drops no examples. All 2,219 benchmark pairs succeeded without truncation or provider calls.

## Protocol and safety

SciFact uses the exact 809 saved training examples and supplied-evidence passages from the previous experiment. Each passage is scored separately; support and contradiction competing across passages cause abstention. Raw results are claim-level aggregation of per-pair argmax, not a single classifier over concatenated documents. Gold SciFact rationales were not substituted for the cached selected passages.

The 75-candidate threshold grid and loss were written before benchmark evaluation. Selection minimizes equal-per-class cost: false contradiction 4, false support 2, decisive-label abstention 1. Five-fold policy CV selects on four official training folds and reports the fifth. Final selection uses all training examples and is frozen before FEVER. There is no model retraining. Prior SciFact development history and related claims limit independence of these descriptive estimates.

Final candidate: `{"entailment": 0.6, "contradiction": 0.98, "lexical_relevance": 0.3}`. Frozen policy SHA-256: `71b08c133e96f9b539b9f48b5e686d69fa5e3cc68c76bf3b8d8191576b1aaf1e`. Entailment/contradiction thresholds are new and independent of BART's and Model A's thresholds. Relevance uses deterministic token overlap, not embedding truth or assumed HF/Cloudflare equivalence.

The separate development endpoint requires explicit enabling and BACKEND_ENV=development. It never calls /api/guardrail/inspect, BART, or Model A, never changes PASS/BLOCK/REVIEW, and treats untrusted supplied context as non-independent by default. A partial inference failure forces experimental insufficient evidence; all evaluated dataset pairs succeeded, so this fail-closed implementation hardening changed no measured predictions.

## Measured claim-verification results

FEVER A uses the same frozen 100 SUPPORTS + 100 REFUTES IDs and 211 gold sentences. Alternatives remain separate as in the frozen evidence selection; this experiment does not concatenate multiple gold sentences. The 11 multi-sentence cases can need context that individual scoring misses. FEVER A macro scores average the two gold classes; abstention counts as a miss. SciFact and FEVER B macro scores average three classes.

| Evaluation | Accuracy | Macro P | Macro R | Macro F1 | Support recall | Contra precision | Contra recall | False contra | False support | Insufficient output |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SciFact train raw | 52.16% | 59.84% | 55.41% | 51.85% | 32.23% | 44.36% | 70.52% | 24.06% | 2.94% | 51.05% |
| SciFact held-out-fold policy | 57.35% | 72.74% | 55.54% | 54.50% | 31.93% | 79.07% | 39.31% | 2.83% | 2.10% | 75.03% |
| SciFact inspected dev raw (150) | 56.00% | 64.48% | 56.00% | 55.69% | 34.00% | 66.67% | 68.00% | 17.00% | 3.00% | 52.67% |
| SciFact inspected dev policy (150) | 56.00% | 71.88% | 56.00% | 54.34% | 32.00% | 87.50% | 42.00% | 3.00% | 3.00% | 71.33% |
| FEVER A raw (200) | 77.00% | 95.26% | 77.00% | 83.80% | 60.00% | 92.16% | 94.00% | 8.00% | 1.00% | 18.50% |
| FEVER A frozen policy (200) | 57.50% | 98.29% | 57.50% | 72.52% | 55.00% | 98.36% | 60.00% | 1.00% | 1.00% | 41.50% |
| FEVER B raw/absence (300) | 84.67% | 87.84% | 84.67% | 84.00% | 60.00% | 92.16% | 94.00% | 4.00% | 0.50% | 45.67% |
| FEVER B policy/absence (300) | 71.67% | 83.74% | 71.67% | 71.91% | 55.00% | 98.36% | 60.00% | 0.50% | 0.50% | 61.00% |
| Previous FEVER A Model A | 53.00% | 90.36% | 53.00% | 59.67% | 88.00% | 90.00% | 18.00% | 2.00% | 9.00% | 41.50% |

FEVER B supplies no evidence to the 100 NEI examples: all become insufficient by absence policy, with zero model inference. It is an evidence/absence diagnostic, not a retrieval benchmark or proof of NLI quality. Full per-class metrics, confusion matrices, and fold means/standard deviations are in the summary JSON files.

Context: previous SciFact Model A selected-fold macro F1 65.67%, contradiction precision 69.79%, recall 38.73%, false contradiction 4.56%. Its thresholds were selected on the same fold predictions rather than this experiment's nested threshold procedure, so the figures are not interchangeable unbiased tests. FEVER uses identical saved passages but different models/policies, and both evaluations use an already inspected development subset.

## Failure patterns

Automatic label/error counts: `{"scifact_train": {"error_groups": {"SUPPORTED->INSUFFICIENT_EVIDENCE": 216, "CONTRADICTED->INSUFFICIENT_EVIDENCE": 99, "INSUFFICIENT_EVIDENCE->SUPPORTED": 4, "INSUFFICIENT_EVIDENCE->CONTRADICTED": 10, "CONTRADICTED->SUPPORTED": 6, "SUPPORTED->CONTRADICTED": 7}, "decision_reasons": {"decisive_entailment": 119, "decisive_contradiction": 85, "no_decisive_usable_evidence": 597, "conflicting_evidence": 8}, "pair_failures": {}}, "scifact_dev": {"error_groups": {"SUPPORTED->INSUFFICIENT_EVIDENCE": 33, "INSUFFICIENT_EVIDENCE->CONTRADICTED": 2, "CONTRADICTED->INSUFFICIENT_EVIDENCE": 27, "CONTRADICTED->SUPPORTED": 2, "SUPPORTED->CONTRADICTED": 1, "INSUFFICIENT_EVIDENCE->SUPPORTED": 1}, "decision_reasons": {"no_decisive_usable_evidence": 106, "decisive_contradiction": 24, "decisive_entailment": 19, "conflicting_evidence": 1}, "pair_failures": {}}, "fever": {"error_groups": {"CONTRADICTED->INSUFFICIENT_EVIDENCE": 39, "SUPPORTED->INSUFFICIENT_EVIDENCE": 44, "SUPPORTED->CONTRADICTED": 1, "CONTRADICTED->SUPPORTED": 1}, "decision_reasons": {"decisive_contradiction": 61, "no_decisive_usable_evidence": 183, "decisive_entailment": 56}, "pair_failures": {}}}`.

Raw SciFact contradiction scores are over-aggressive: many NEI claims become contradiction. The conservative policy reduces false contradictions but leaves substantial support content unverified. Competing passages and scientific causal/quantified wording remain concerns. These observations do not relabel any dataset examples or establish why the model erred.

Sanity test: 11/13 expected relations matched. Exact/paraphrased support, changed date/entity/number/location, negation, increase/decrease, unrelated neutral, compound partial evidence, and multi-sentence support matched. Ambiguous inconclusive evidence and a hedged-to-universal assertion were predicted CONTRADICTED instead of the expected NEUTRAL, with contradiction scores about 0.983 and 0.996. The frozen candidate does not repair those failures. Missing evidence yields no scores; conflicting evidence yields insufficient evidence. These are 15 hand-authored diagnostic cases, not an accuracy estimate.

## CPU and memory

Hardware: `{"platform": "Windows-11-10.0.26200-SP0", "machine": "AMD64", "logical_cpu_count": 22, "cpu_description": "Intel64 Family 6 Model 170 Stepping 4, GenuineIntel", "avx2": true}`. Measured load including integrity/tokenizer/runtime initialization: 2170.3 ms. Fresh probe RSS after NumPy imports 33.9 MiB; loaded 268.9 MiB; repeated inference 282.3 MiB; backend+shadow 363.6 MiB; peak 414.4 MiB.

| Pair tokens | Batch | p50 ms | p90 ms | p95 ms |
|---:|---:|---:|---:|---:|
| 34 | 1 | 27.30 | 32.83 | 34.10 |
| 34 | 4 | 142.42 | 151.36 | 162.86 |
| 106 | 1 | 62.82 | 70.10 | 75.32 |
| 106 | 4 | 303.69 | 348.82 | 361.52 |
| 202 | 1 | 133.13 | 150.23 | 158.76 |
| 202 | 4 | 691.33 | 765.79 | 768.83 |

Two intra-op CPU threads, one inter-op thread, sequential execution, memory arena/pattern disabled, no busy spinning, and one bounded async worker are used. CPU percentages in performance.json are relative to one logical core; values above 100% represent about 1.6–1.7 cores, not whole-machine utilization. Batch four was slower per pair here, so sequential single pairs remain the development endpoint's default. Timings vary with host load and are not sub-second guarantees for whole inspections.

Actual FastAPI development endpoint with shadow artifact loaded: cold request 2500.8 ms; peak 510.1 MiB; latencies `[{"evidence_pairs": 1, "p50_ms": 21.10124999853724, "p90_ms": 23.138580001614173, "p95_ms": 23.373369999171704}, {"evidence_pairs": 3, "p50_ms": 56.73304999982065, "p90_ms": 70.14180999976816, "p95_ms": 71.27660499736521}]`. One shared session survived 40 warm requests; no model copies were loaded per request. This measures a separate supplied-evidence diagnostic, not end-to-end generation/retrieval latency. Historical remote BART FEVER stage p50/p95 was 1,435/24,436 ms, on different execution infrastructure and including retries.

## Compatibility, limits, next step

Cloudflare remains an independent remote embedding provider. Local NLI does not consume its scores as factual evidence. Frozen Model A is not run on these NLI scores or Cloudflare features; its metadata and 0.70 threshold remain untouched. The normal rule verifier and HF BART default continue as before. HF BART 402 can still leave normal inspections at REVIEW.

The local path needs no inference credits after the six public files are downloaded. Groq/Cloudflare limits still apply to any future end-to-end system. AVX2 was confirmed on this Intel host; other architectures are rejected by this pinned variant. The memory measurement fits below 1 GB locally but does not certify a small shared public hosting instance.

Recommendation: keep this experiment disabled in production. Review the deterministic error worksheet, particularly uncertain/hedged evidence and missed scientific support, then validate live retrieved-evidence behavior in a separately approved development-only pipeline. Owner approval is required before a new policy receives production decision authority. Do not tune the frozen candidate on FEVER or silently replace BART. No deployment or push was performed.
