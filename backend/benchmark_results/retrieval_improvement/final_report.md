# Frozen evidence retrieval comparison

All 36 fixed claims completed for both strategies (72 case/strategy records). The primary held-out comparison is 27 cases; development diagnostics are separate. Reference expectations are assistant-authored and source-grounded. No independent human validation, statistical significance, or production readiness is claimed.

## held_out

| Metric | Baseline | Candidate v1 |
| --- | ---: | ---: |
| Examples | 27 | 27 |
| Support recall | 55.56% | 44.44% |
| Contradiction recall | 22.22% | 22.22% |
| Contradiction precision | 66.67% | 100.00% |
| False contradiction | 5.56% | 0.00% |
| False support | 5.56% | 0.00% |
| Insufficient-evidence output | 66.67% | 77.78% |
| Macro F1 against reference expectations | 55.56% | 52.63% |
| Incorrect support decisions | 1 | 0 |
| Incorrect contradiction decisions | 1 | 0 |
| Reference article found in search | 19 | 27 |
| Selected decisive-reference-signature hits | 7 | 13 |
| Decisive-reference-signature hit rate | 38.89% | 72.22% |
| Reference-topic hit count | 17 | 22 |
| Reference-article precision proxy | 64.15% | 91.43% |
| Other-reference-page selections | 19 | 6 |
| Median candidate passages | 2 | 24 |
| Total p50 / p95 ms, mixed cache | 1253.2 / 1724.9 | 1209.8 / 2562.4 |
| Wikipedia p50 / p95 ms, mixed cache | 1012.9 / 1318.7 | 878.7 / 2092.1 |
| Cloudflare p50 / p95 ms, mixed cache | 139.7 / 281.8 | 231.6 / 558.0 |
| ONNX p50 / p95 ms, cache hits excluded from work | 46.8 / 59.0 | 80.2 / 130.8 |

Semantic evidence precision@3 and exhaustive recall@3 remain unmeasured; title/regex signature matches are transparent proxies that can over- or under-count decisive evidence.

## development

| Metric | Baseline | Candidate v1 |
| --- | ---: | ---: |
| Examples | 9 | 9 |
| Support recall | 40.00% | 20.00% |
| Contradiction recall | 50.00% | 0.00% |
| Contradiction precision | 100.00% | 0.00% |
| False contradiction | 0.00% | 0.00% |
| False support | 0.00% | 0.00% |
| Insufficient-evidence output | 66.67% | 88.89% |
| Macro F1 against reference expectations | 57.94% | 24.44% |
| Incorrect support decisions | 0 | 0 |
| Incorrect contradiction decisions | 0 | 0 |
| Reference article found in search | 5 | 8 |
| Selected decisive-reference-signature hits | 2 | 5 |
| Decisive-reference-signature hit rate | 28.57% | 71.43% |
| Reference-topic hit count | 4 | 8 |
| Reference-article precision proxy | 44.44% | 77.78% |
| Other-reference-page selections | 10 | 6 |
| Median candidate passages | 2 | 24 |
| Total p50 / p95 ms, mixed cache | 344.2 / 1856.4 | 2664.6 / 3344.8 |
| Wikipedia p50 / p95 ms, mixed cache | 1.1 / 1026.9 | 1556.7 / 2569.6 |
| Cloudflare p50 / p95 ms, mixed cache | 191.6 / 501.5 | 328.0 / 1003.6 |
| ONNX p50 / p95 ms, cache hits excluded from work | 47.8 / 62.6 | 119.1 / 164.1 |

Semantic evidence precision@3 and exhaustive recall@3 remain unmeasured; title/regex signature matches are transparent proxies that can over- or under-count decisive evidence.

## all

| Metric | Baseline | Candidate v1 |
| --- | ---: | ---: |
| Examples | 36 | 36 |
| Support recall | 50.00% | 35.71% |
| Contradiction recall | 27.27% | 18.18% |
| Contradiction precision | 75.00% | 100.00% |
| False contradiction | 4.00% | 0.00% |
| False support | 4.55% | 0.00% |
| Insufficient-evidence output | 66.67% | 80.56% |
| Macro F1 against reference expectations | 55.50% | 46.13% |
| Incorrect support decisions | 1 | 0 |
| Incorrect contradiction decisions | 1 | 0 |
| Reference article found in search | 24 | 35 |
| Selected decisive-reference-signature hits | 9 | 18 |
| Decisive-reference-signature hit rate | 36.00% | 72.00% |
| Reference-topic hit count | 21 | 30 |
| Reference-article precision proxy | 59.15% | 87.63% |
| Other-reference-page selections | 29 | 12 |
| Median candidate passages | 2.0 | 24.0 |
| Total p50 / p95 ms, mixed cache | 1238.7 / 1870.6 | 1403.9 / 3141.1 |
| Wikipedia p50 / p95 ms, mixed cache | 996.7 / 1242.6 | 941.8 / 2330.6 |
| Cloudflare p50 / p95 ms, mixed cache | 173.0 / 412.6 | 254.0 / 699.1 |
| ONNX p50 / p95 ms, cache hits excluded from work | 47.4 / 62.6 | 86.0 / 157.4 |

Semantic evidence precision@3 and exhaustive recall@3 remain unmeasured; title/regex signature matches are transparent proxies that can over- or under-count decisive evidence.

## Interpretation and decision

GO for retaining candidate_v1 as an explicitly selected development comparison; NO-GO for default or production promotion. Baseline remains the default. The source coverage proxies improve, but support coverage falls and abstention rises. Zero observed false decisive outputs on this small set is not evidence that the NLI interpretation problem is solved.

Observed examples separate the stages: Fleming gains its contiguous named context and support. Rosetta Stone gains a discovery sentence with entailment .997, yet an unrelated selected passage containing 'after' causes whole-claim abstention. Octopus three-heart evidence scores entailment .996, but a true passage about two branchial hearts scores contradiction .994 and triggers conflict review. Sydney's false national-capital claim still receives raw entailment .865 on state-capital text; the candidate abstains because another passage contains 'would', not because the model corrected its national/state distinction. The qualifier guard's broad suppression is safety-compatible but brittle.

Eiffel replica/other-tower mentions remain eligible; expansion is not sufficient disambiguation. Ada birth evidence can lose out to incidental birth mentions. Before/after language suppresses otherwise decisive Voyager date evidence. Uncertain and unestablished compound references abstained in this sample. No changes to frozen thresholds or guard were made after observing these cases.

The next authorized work should be review of the saved selected-passage worksheet and evidence attribution/qualifier scope in a separate protocol. This experiment does not authorize policy tuning, model training, deployment, or giving NLI production authority.

## Expansion versus same-pool selection

On the identical baseline pool, the candidate selection gate retains 7 of the baseline's nine signature-hit cases. Expanded retrieval/context reaches eighteen. The coverage gain therefore comes from retrieving/contextualizing more source text, not from evidence that a different embedding rank alone recovers missing information.

## Resource accounting

```json
{
  "evaluation_and_smoke_requests": {
    "wikipedia_cache_hits": 126,
    "embedding_text_cache_hits": 405,
    "cloudflare_embeddings_requests": 70,
    "wikipedia_requests": 118,
    "local_nli_pairs": 165,
    "local_nli_cache_hits": 21,
    "groq_requests": 10
  },
  "initial_diagnosis": {
    "wikipedia_requests": 10
  },
  "session_count": 4,
  "peak_rss_bytes": 463974400,
  "wall_seconds": 116.34079870000278,
  "model_load_ms_observations": [
    1532.8711999973166,
    2054.5193999932962
  ],
  "provider_failures": [],
  "monetary_cost": null,
  "billing_note": "No paid plan/fallback; exact monetary billing not measured."
}
```

Peak measured process RSS: 442.5 MiB. This is a local process measurement, not a 512 MiB hosting guarantee. Cold request budgets are two Wikipedia calls baseline versus at most four candidate; caches and shared subject families reduce actual counts. Baseline runs first. Mixed-cache latencies are operational observations, not randomized cold-provider benchmarks.

Detailed reference labels, search results, selected passages, source URLs, and all three scores are in case_results.md. Provider payload caches and raw traces stay local/ignored.
