# Local CPU ONNX NLI experiment

Decision: **GO for a separate development diagnostic; NO-GO for replacing the production verifier.** The local model is fast and fits the measured memory budget, but scientific support coverage is poor and uncertain evidence can produce false contradictions. Normal Aegis inspection continues to use the existing HF BART and frozen rules. A BART 402 can therefore still produce REVIEW.

## Model, provenance, and dependencies

The official [cross-encoder/nli-deberta-v3-xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall) model declares Apache-2.0 in its pinned model card. It is based on Microsoft's DeBERTa v3 xsmall and was trained on SNLI/MultiNLI. This experiment performs no training or calibration.

- Revision: `a150876415327c80daeff35ca6f68f5ed8cf5c24`.
- Official file: `onnx/model_quint8_avx2.onnx`, 87,377,068 bytes (83.33 MiB).
- ONNX SHA-256: `21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337`.
- Runtime: `onnxruntime==1.31.0` CPU, `tokenizers==0.23.3`, existing NumPy. No torch, transformers, sentence-transformers, GPU, or hosted inference.
- Required files: ONNX model, `tokenizer.json`, `config.json`, `tokenizer_config.json`, `special_tokens_map.json`, and `README.md` for attribution/license provenance. `spm.model` is unnecessary because the complete fast tokenizer is pinned.
- Every file's exact size and SHA-256 are recorded in [the manifest](../backend/app/local_nli_manifest.json). The downloaded config confirms `0=contradiction`, `1=entailment`, `2=neutral`, and a 512-token maximum.

The [official ONNX directory](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/tree/a150876415327c80daeff35ca6f68f5ed8cf5c24/onnx) supplies this quantized variant. AVX2 support was observed on the Intel Core Ultra 9 185H used here. Other CPUs are rejected rather than silently receiving an unsuitable model. A compatible official variant would require a separate explicit compatibility check. Weights remain local and ignored; no redistribution decision was made. The model-card license declaration is recorded rather than claiming that a separate upstream LICENSE file was present.

## Reproduce locally

From `backend`, using the existing project environment:

```powershell
.venv/Scripts/python -m pip install -r requirements-local-nli.txt
.venv/Scripts/python -m scripts.download_local_nli
.venv/Scripts/python -m scripts.probe_local_nli
.venv/Scripts/python -m scripts.probe_local_nli --service
.venv/Scripts/python -m scripts.run_local_nli_experiment --stage smoke
.venv/Scripts/python -m scripts.run_local_nli_experiment --stage train
.venv/Scripts/python -m scripts.run_local_nli_experiment --stage evaluate
.venv/Scripts/python -m scripts.report_local_nli
```

Only the explicit downloader contacts public model-file hosting. It verifies each file before atomically installing it and reuses exact cached files. No inference token or inference credit is used. Backend startup and ordinary tests never download anything. Model files default to `backend/.local_models/<revision>/`; an administrator-configured directory must contain exactly the same trusted bytes. Paths cannot be supplied in an API request.

The benchmark requires the pre-existing SciFact training/dev prediction JSONL and the frozen FEVER prediction/sample files, which contain saved evidence. It refuses changed source hashes, sample IDs, model metadata, or settings when resuming. Missing local source data must be restored from the original experiment; do not invent it or substitute another sample. Raw predictions/caches remain ignored. Summaries go under `backend/benchmark_results/local_nli_experiment/`.

## Inference and failure semantics

Evidence is always the **premise**; claim is always the **hypothesis**. The fast tokenizer preserves this order, special tokens, and attention masks. ONNX names/types/shapes must be `input_ids`/`attention_mask`, int64 rank two, and one float logits output with three labels. Count, alignment, finite logits, and normalized scores are validated.

The 512-token model is bounded to **256 total pair tokens** for this experiment. Overlength inputs are rejected with `input_too_long_no_truncation`; they are never silently shortened. Normalized logits expose `entailment_score`, `contradiction_score`, `neutral_score`, `predicted_nli_class`, and `score_is_calibrated=false`. They are not truth probabilities.

One shared lazy session per app instance runs on CPU only, with two intra-op threads, one inter-op thread, sequential graph execution, disabled spinning and memory arena/pattern, and a maximum batch of four. [ONNX Runtime threading documentation](https://onnxruntime.ai/docs/performance/tune-performance/threading.html) explains the settings. Async work runs in a single worker; queue acquisition is bounded to one second and inference waiting defaults to 20 seconds. A timeout keeps the worker slot occupied until native inference actually ends, preventing runaway background work or extra model copies. Native execution cannot be force-killed safely by cancelling a Python await; later callers receive saturation errors until it finishes.

Missing/incomplete/corrupt artifacts, unsupported CPU, dependency/load errors, bad tensors, overlength input, timeout, saturation, or memory pressure yield explicit diagnostic errors and experimental INSUFFICIENT_EVIDENCE. Any partial inference failure forces review rather than hiding a potentially conflicting passage. None of the 2,219 benchmark pairs failed. The runtime refuses loading under high process RSS and refuses usable outputs at or above 1 GB. The explicit probe also checks process peak RSS; this is not a hard OS sandbox against every possible transient allocation.

## Experimental policy and separation from BART

The historical BART adapter computes binary support with neutral excluded. Low BART support is not a contradiction score. The local NLI model produces three mutually normalized, uncalibrated class scores. Historical BART thresholds, the request's 0.75 block threshold, and Model A's 0.70 abstention threshold have no meaning for these new scores.

A separate 75-candidate policy grid was declared before evaluation: entailment 0.6–0.95, contradiction 0.7–0.98, lexical relevance 0/0.15/0.3. Selection minimizes mean per-gold-class cost: false contradiction 4, false support 2, decisive-label abstention 1, correct 0. Ties use macro F1, fewer false contradictions, then higher thresholds. Five official SciFact training folds select on four folds and evaluate the fifth. No NLI weights are learned.

The all-training selection froze **entailment 0.60, contradiction 0.98, lexical overlap 0.30** before FEVER inference. These are diagnostic operating points, not calibrated probabilities. Independent relevant passages can provide either signal; competing support and contradiction cause INSUFFICIENT_EVIDENCE. Scores are never averaged. Neutral and low entailment alone cannot cause contradiction. Token overlap is only a relevance screen and has its own limitations.

Cloudflare BGE remains independent and can rank evidence in the normal pipeline. The experimental policy does not assume Cloudflare and HF embedding distributions are equivalent. Frozen Model A never consumes the local NLI scores; its existing Cloudflare incompatibility protection remains active.

## Measured results

SciFact uses the same 809 cached training examples and selected supplied-evidence passages as the old experiment, rather than replacing them with gold rationales. The inspected 150-example dev sample is a descriptive comparison. FEVER uses the original frozen 300 IDs: 200 gold-evidence SUPPORTS/REFUTES cases and 100 NEI cases with no evidence. No Groq, Wikimedia, embedding, or hosted verifier requests were made.

| Evaluation | Macro F1 | Support recall | Contradiction precision | Contradiction recall | False contradiction | Insufficient output |
|---|---:|---:|---:|---:|---:|---:|
| SciFact training raw argmax aggregation | 51.85% | 32.23% | 44.36% | 70.52% | 24.06% | 51.05% |
| SciFact held-out-fold selected policy | 54.50% | 31.93% | 79.07% | 39.31% | 2.83% | 75.03% |
| SciFact inspected dev raw | 55.69% | 34.00% | 66.67% | 68.00% | 17.00% | 52.67% |
| SciFact inspected dev policy | 54.34% | 32.00% | 87.50% | 42.00% | 3.00% | 71.33% |
| FEVER A raw argmax aggregation | 83.80% | 60.00% | 92.16% | 94.00% | 8.00% | 18.50% |
| FEVER A frozen policy | 72.52% | 55.00% | 98.36% | 60.00% | 1.00% | 41.50% |
| Previous FEVER A Model A, context only | 59.67% | 88.00% | 90.00% | 18.00% | 2.00% | 41.50% |

FEVER A accuracy is 77% raw and 57.5% with the conservative policy; false support is 1% for both. FEVER A macro F1 averages the two gold classes with abstentions counted as misses. SciFact macro F1 averages all three classes. The previous Model A SciFact 65.67% result used a different threshold-selection procedure, so it is contextual rather than a strictly matched estimate. No significance or population-wide superiority is claimed.

FEVER B policy accuracy is 71.67% and macro F1 71.91%, but all 100 NEI successes come from evidence absence, with **zero** model inference. This is neither a retrieval benchmark nor proof of neutral discrimination. The 11 multi-sentence FEVER evidence cases were scored passage by passage, matching the saved evidence conditions; missing cross-sentence context remains a limitation.

All per-class precision/recall/F1, confusion matrices, fold statistics, threshold trade-offs, errors, and accounting are in the [generated report](../backend/benchmark_results/local_nli_experiment/experiment_report.md) and adjacent JSON. Predictions and an error-inspection worksheet stay local; reviewer notes are blank.

## Sanity checks, CPU, and memory

The real model matched 11 of 13 expected semantic relations. Exact/paraphrased support, wrong date/entity/number/location, negation, direction reversal, unrelated neutral, partial compound evidence, and multi-sentence support matched. Missing evidence produced no scores; opposing passages caused abstention. Two concerning failures remain:

- Inconclusive evidence saying a treatment *might* work produced contradiction score **0.983** for “The treatment works.”
- Evidence saying a drug *may* help *some* patients produced contradiction score **0.996** for an unqualified universal claim.

Those uncertainty cases were expected to be neutral. The frozen candidate does not fix them. Scores for every case are retained in `sanity_results.json`; hand-authored diagnostics are not an accuracy benchmark.

On the AVX2 Intel laptop, model load including hashing/tokenizer/ORT initialization was about **2.17 seconds**. Probe peak RSS was **414.4 MiB**. Loaded RSS was 268.9 MiB; after repeated inference 282.3 MiB; with backend imports and optional shadow Model A 363.6 MiB. These are measured working-set values, not file-size estimates. The service probe additionally measures a real FastAPI lifespan with shadow loaded; see `service_performance.json` for its separate measurements.

| Total tokens/pair | Single-pair p50 | Single-pair p95 | Batch-four p50 |
|---:|---:|---:|---:|
| 34 | 27.3 ms | 34.1 ms | 142.4 ms |
| 106 | 62.8 ms | 75.3 ms | 303.7 ms |
| 202 | 133.1 ms | 158.8 ms | 691.3 ms |

Batch-four was slower per pair here; the endpoint uses sequential single pairs. The benchmark recorded about 1.6–1.7 CPU cores of activity with two configured intra-op threads, not 160% of the whole 22-logical-CPU machine. Historical remote BART FEVER p50/p95 was about 1.4/24.4 seconds, including retries and different serving conditions. No universal speedup or hosting-memory guarantee follows from this laptop measurement.

## Development endpoint, opt-in only

Set these locally only after downloading the pinned files:

```env
BACKEND_ENV=development
AEGIS_LOCAL_NLI_ENABLED=true
AEGIS_LOCAL_NLI_MODEL_PATH=
AEGIS_LOCAL_NLI_MAX_LENGTH=256
AEGIS_LOCAL_NLI_MAX_CONCURRENCY=1
AEGIS_LOCAL_NLI_CPU_THREADS=2
AEGIS_LOCAL_NLI_TIMEOUT_SECONDS=20
```

`POST /api/experimental/local-nli` accepts:

```json
{
  "claim": "The Eiffel Tower opened in 1889.",
  "evidence": [{
    "text": "The Eiffel Tower opened in 1889.",
    "source": "explicit development fixture",
    "independent": true
  }]
}
```

It returns scores, provenance, experimental claim status, policy, latency, provider health, and `production_decision_authority=false`. Supplied context defaults to `independent=false`; the caller must identify independent evidence explicitly. This endpoint does not authenticate source correctness, retrieve evidence, or return an authoritative PASS/BLOCK verdict. It is unavailable unless explicitly enabled in development and remains unavailable for `BACKEND_ENV=production`. Normal `/api/guardrail/inspect` never loads or calls local NLI, even when the diagnostic is enabled.

Backend runtime requirements and deployment defaults remain unchanged. Do not install the optional group or enable this endpoint on Render/Vercel as part of this experiment. Public model downloads require no inference credits; later generation/retrieval/Cloudflare use would still face their own quotas. “Free” does not mean unlimited capacity.

## Verification and next decision

```powershell
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m pip check
```

Ordinary tests use mock outputs and temporary files and never download or require the model. The real-model probes above are explicit. Optional missing dependencies must not prevent normal app startup. Existing frozen extraction, rule verification, Model A, SciFact, and FEVER artifacts remain unchanged.

Final checks: 308 backend tests passed with one dependency deprecation warning; Ruff check, Ruff format check (68 files), and pip check passed. The existing frontend was also verified: lint, 17 tests, and production build passed. No frontend source was changed in this experiment. The real-model FastAPI service probe peaked at 510.1 MiB, with warm p50/p95 of 21.1/23.4 ms for one short evidence pair and 56.7/71.3 ms for three. That fits the project's 1 GB target on this host but leaves insufficient demonstrated headroom for a 512 MiB public service.

The next step is a review of the fixed error sample, especially scientific support and uncertainty/hedging, followed by a separately approved small development-only evaluation using real retrieved passages. Production policy promotion requires explicit owner approval and stronger safety/coverage evidence. This session adds no NLI authority, deployment, paid service, or GitHub push.
