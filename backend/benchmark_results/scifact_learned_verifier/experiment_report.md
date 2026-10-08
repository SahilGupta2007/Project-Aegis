# SciFact learned-verifier experiment

## Scope and protocol

This measures **claim verification performance on SciFact**. Models use numeric/boolean signals already produced by Aegis; no local neural model, Torch, GPU, paid model, additional judge, FEVER data, IDs, split names, or gold rationale indices are used as features. Official SciFact fold assignments were restricted to training IDs. Remote quota exhaustion limited model development to 638/809 clean training records; this incomplete-coverage bias is a material limitation. The previously inspected 150-example dev sample is only a comparative development evaluation, not a pristine final test.

## Untouched rule baseline (150-example dev sample)

Accuracy 0.3867; macro F1 0.2649; supported recall 0.1600; contradicted recall 0.0000; insufficient-evidence recall 1.0000; false contradiction rate 0.0000; false support rate 0.0100.

Configuration: embedding `BAAI/bge-small-en-v1.5`, verifier `facebook/bart-large-mnli`, mode `binary_entailment`, evidence mode `full_context`, seed 42, thresholds `{'support': 0.8, 'contradiction': 0.8, 'embedding_relevance': 0.55, 'lexical_relevance': 0.35, 'binary_lexical_coverage': 0.7}`. The pre-change source snapshot is `579f5da47c9674cae8e443f2f377dc6b1f0e28fd`. Existing baseline files were not overwritten.

## Training-data cross-validation

| Model | Macro F1 mean ± SD | Support recall | Contradiction recall | False contradiction | False support |
|---|---:|---:|---:|---:|---:|
| A: multiclass logistic | 0.6935 ± 0.0237 | 0.6850 | 0.5845 | 0.1062 | 0.1244 |
| B: two-stage logistic | 0.6952 ± 0.0184 | 0.6706 | 0.7355 | 0.2087 | 0.0972 |

Model A selection: `{'C': 0.1, 'class_weight': None, 'selection_macro_f1': 0.6953340495339857, 'false_contradiction_rate': 0.10647181628392484}`. Model B selection: `{'C': 1.0, 'class_weight': None, 'support_threshold': 0.5, 'contradiction_threshold': 0.3, 'selection_macro_f1': 0.6975261735900035, 'false_contradiction_rate': 0.20876826722338204}`. Hyperparameters and thresholds were selected on training cross-validation by macro F1, with false-contradiction rate as a tie-breaker—not accuracy. Fold-level metrics and full confusion matrices are in `fold_metrics.json`.

## Threshold and abstention trade-off

`INSUFFICIENT_EVIDENCE` is Model B's conservative abstention outcome. `threshold_analysis.json` reports contradiction precision/recall, false contradiction rate, and macro F1 at every investigated threshold; no production policy is asserted.

| Contradiction threshold | Precision | Recall | False contradiction | Macro F1 |
|---:|---:|---:|---:|---:|
| 0.3 | 0.5392 | 0.7358 | 0.2088 | 0.6975 |
| 0.4 | 0.5754 | 0.6478 | 0.1587 | 0.6905 |
| 0.5 | 0.6414 | 0.5849 | 0.1086 | 0.6956 |
| 0.6 | 0.6885 | 0.5283 | 0.0793 | 0.6914 |
| 0.7 | 0.7234 | 0.4277 | 0.0543 | 0.6664 |
| 0.8 | 0.7297 | 0.3396 | 0.0418 | 0.6381 |
| 0.9 | 0.7925 | 0.2642 | 0.0230 | 0.6151 |

## Calibration

Sigmoid calibration was evaluated only inside training folds. Result: `{'method': 'sigmoid', 'uncalibrated': {'multiclass_log_loss': 0.730833832236415, 'multiclass_brier_score': 0.4104448998112289, 'ece_10_equal_width': 0.03830983585606753}, 'calibrated': {'multiclass_log_loss': 0.7453951509490734, 'multiclass_brier_score': 0.4212567982728453, 'ece_10_equal_width': 0.06380162291237476}, 'improved_both_metrics': False, 'used_for_artifact': False}`. Probabilities are advertised as calibrated only when both held-out log loss and Brier score improve.

## Ablations and interpretation

All ablations reuse cached signals. The optional high-dimensional embedding-relation experiment was not run: the aggregate experiment answers the primary question without expanding the model or cache format.

| Aggregate feature set | Macro F1 | Contradiction recall | False contradiction |
|---|---:|---:|---:|
| bart_only | 0.5305 | 0.6919 | 0.3707 |
| bart_plus_embedding | 0.6772 | 0.6849 | 0.1931 |
| bart_plus_lexical | 0.6669 | 0.5346 | 0.1143 |
| bart_plus_embedding_plus_lexical | 0.6791 | 0.6287 | 0.1627 |
| all_aggregate | 0.6935 | 0.5845 | 0.1062 |
| all_minus_mismatch_flags | 0.6950 | 0.5779 | 0.1039 |

Standardized coefficients are associative, not causal. The leading coefficients are:

```json
{
  "model_a": {
    "CONTRADICTED": [
      [
        "claim_character_count",
        0.35415532304953395
      ],
      [
        "claim_token_count",
        -0.27301498041467387
      ],
      [
        "claim_numeric_count",
        -0.2148066311537591
      ],
      [
        "evidence_numeric_count",
        0.20414139653613725
      ],
      [
        "negation_mismatch",
        0.19004244779068294
      ],
      [
        "support_min",
        -0.18740680120916406
      ],
      [
        "evidence_character_count",
        0.17729535046994693
      ]
    ],
    "INSUFFICIENT_EVIDENCE": [
      [
        "claim_token_count",
        0.4388664930139099
      ],
      [
        "claim_character_count",
        -0.3179464615049398
      ],
      [
        "negation_mismatch",
        -0.2456367227284639
      ],
      [
        "lexical_min",
        -0.24349029724329138
      ],
      [
        "embedding_mean",
        -0.20557795559129685
      ],
      [
        "lexical_mean",
        -0.19735976894878385
      ],
      [
        "high_support_passage_count",
        -0.1969190933663993
      ]
    ],
    "SUPPORTED": [
      [
        "high_support_passage_count",
        0.3686712780908523
      ],
      [
        "relevant_passage_count",
        -0.23028137155673473
      ],
      [
        "support_top_gap",
        0.1759428001472078
      ],
      [
        "support_x_lexical",
        0.1727622434912956
      ],
      [
        "claim_token_count",
        -0.16585151259923633
      ],
      [
        "evidence_numeric_count",
        -0.14770573355753255
      ],
      [
        "support_x_embedding",
        0.138855248911822
      ]
    ]
  },
  "model_b_support_stage": {
    "toward_True": [
      [
        "high_support_passage_count",
        0.9449463990895033
      ],
      [
        "lexical_min",
        0.5371235569804507
      ],
      [
        "support_x_lexical",
        0.5167354729098996
      ],
      [
        "lexical_max",
        0.5121054649479934
      ],
      [
        "embedding_mean",
        0.47890878242239165
      ],
      [
        "lexical_std",
        0.47152110167077216
      ],
      [
        "support_x_embedding",
        0.465259390125804
      ]
    ],
    "toward_False": [
      [
        "embedding_x_lexical",
        -1.563753687893525
      ],
      [
        "relevant_passage_count",
        -0.45752140468150543
      ],
      [
        "claim_token_count",
        -0.3231252742042866
      ],
      [
        "evidence_numeric_count",
        -0.2978168325487409
      ],
      [
        "support_second",
        -0.2682595574588547
      ],
      [
        "supporting_document_count",
        -0.26613845883497805
      ],
      [
        "evidence_character_count",
        -0.2588994414772417
      ]
    ]
  },
  "model_b_contradiction_stage": {
    "toward_True": [
      [
        "claim_character_count",
        0.9190120593478769
      ],
      [
        "negation_mismatch",
        0.8199002549189864
      ],
      [
        "lexical_min",
        0.7041783349285009
      ],
      [
        "supporting_document_count",
        0.6294161333148502
      ],
      [
        "embedding_std",
        0.4195233500657016
      ],
      [
        "lexical_mean",
        0.38617832646626116
      ],
      [
        "evidence_character_count",
        0.3847178942196449
      ]
    ],
    "toward_False": [
      [
        "claim_token_count",
        -0.9252949615015622
      ],
      [
        "high_support_passage_count",
        -0.6033113080748114
      ],
      [
        "claim_numeric_count",
        -0.38012133275322196
      ],
      [
        "evidence_token_count",
        -0.34688003664786826
      ],
      [
        "support_x_lexical",
        -0.29977764980497645
      ],
      [
        "support_max",
        -0.2992760841662618
      ],
      [
        "support_second",
        -0.2932294190198252
      ]
    ]
  }
}
```

Approximate, rule-based contradiction categories: `{'model_a': {'recovered': {'explicit negation': 10, 'other semantic contradiction': 9, 'relation/predicate reversal': 7, 'increase/decrease or directional contradiction': 2}, 'missed': {'explicit negation': 7, 'other semantic contradiction': 4, 'increase/decrease or directional contradiction': 8, 'relation/predicate reversal': 2, 'numeric/year/value conflict': 1}}, 'model_b': {'recovered': {'explicit negation': 12, 'other semantic contradiction': 12, 'relation/predicate reversal': 8, 'increase/decrease or directional contradiction': 6}, 'missed': {'explicit negation': 5, 'increase/decrease or directional contradiction': 4, 'relation/predicate reversal': 1, 'numeric/year/value conflict': 1, 'other semantic contradiction': 1}}}`. These are error-analysis heuristics, not extra labels or model inputs.

## Same 150-example dev comparison

| System | Accuracy | Macro F1 | Support P/R | Contradiction P/R | No-info recall | False contradiction | False support |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rules | 0.3867 | 0.2649 | 0.8889/0.1600 | 0.0000/0.0000 | 1.0000 | 0.0000 | 0.0100 |
| Model A | 0.7600 | 0.7569 | 0.9111/0.8200 | 0.7778/0.5600 | 0.9000 | 0.0800 | 0.0400 |
| Model B | 0.7600 | 0.7625 | 0.9231/0.7200 | 0.6909/0.7600 | 0.8000 | 0.1700 | 0.0300 |

## Deployment footprint and conclusion

Conservative development artifact: **Model A: multiclass logistic regression (conservative candidate)**. Model B gained contradiction recall but approximately doubled false contradictions for only a small macro-F1 change, so both are serialized and no production objective is declared. Primary artifact size: 3106 bytes; two-stage artifact size: 3766 bytes. Measured primary local prediction latency: 0.0072 ms/example. A fresh-process load increased RSS by 93.5 MiB (mostly Python/scikit-learn), comfortably below 1 GB. Remote-call requirements are unchanged because classification consumes existing signals.

Production behavior was **not changed** in this pass; rules remain the only production mode. The learned artifact is experimental and internal. Main limitations: 171 training records lack signals after free remote quota exhaustion; model selection and estimates share the training cross-validation protocol; the dev sample was previously inspected; contradiction categories are approximate; results do not establish performance outside SciFact or for hallucination detection. Recommended next experiment: finish the missing cached signals when free quota resets, rerun the frozen protocol, then evaluate on a genuinely untouched SciFact-compatible holdout before optional production integration.
