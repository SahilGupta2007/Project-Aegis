# Frozen SciFact learned-verifier candidate

This measures claim-verification performance on SciFact. The completed feature matrix has 809/809 clean records. Model development used the five official training folds. The previously inspected 150-example dev sample is a development comparison, not an unbiased final test. Production rules remain active; the candidate is frozen for later shadow-mode integration.

Feature matrix SHA-256: `d3b5b42a10f3adae0912a10d99dd794adb4da34be446c06c543dc37cd18eb2f8`. Signal file SHA-256: `1e48d8626d3f09aca60c1ebe5bc717fc2e731268233209e8613f6ffc35cf8df7`.

## Training-fold comparison

| Model | Accuracy | Macro precision | Macro recall | Macro F1 | Contradiction precision | Contradiction recall | False contradiction | False support | No-info recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A selected 0.70 | 0.6959 | 0.7089 | 0.6518 | 0.6567 | 0.6979 | 0.3873 | 0.0456 | 0.1153 | 0.8783 |
| B selected | 0.7145 | 0.6977 | 0.6968 | 0.6955 | 0.5896 | 0.5896 | 0.1116 | 0.1258 | 0.7961 |

Fold-level confusion matrices and mean/standard deviation of every major metric are in `fold_metrics.json` and `summary.json`. Hyperparameters were selected with the prior frozen search space and macro-F1 selection rule. The additional Model A threshold was selected from training-fold predictions only; these selection and evaluation folds overlap, so their estimates may be optimistic.

## Model A contradiction operating points

| Threshold | Contradiction precision | Recall | False contradiction | Macro F1 | No-info prediction rate |
|---:|---:|---:|---:|---:|---:|
| 0.00 | 0.5211 | 0.6416 | 0.1604 | 0.6895 | 0.3857 |
| 0.30 | 0.5211 | 0.6416 | 0.1604 | 0.6895 | 0.3857 |
| 0.40 | 0.5266 | 0.6301 | 0.1541 | 0.6888 | 0.3931 |
| 0.50 | 0.5801 | 0.6069 | 0.1195 | 0.6976 | 0.4252 |
| 0.60 | 0.6176 | 0.4855 | 0.0818 | 0.6763 | 0.4808 |
| 0.70 selected | 0.6979 | 0.3873 | 0.0456 | 0.6567 | 0.5303 |
| 0.80 | 0.7500 | 0.2601 | 0.0236 | 0.6141 | 0.5748 |
| 0.90 | 0.8387 | 0.1503 | 0.0079 | 0.5642 | 0.6106 |

The 0.70 point trades contradiction recall for fewer false contradiction decisions. It abstains to INSUFFICIENT_EVIDENCE when a raw Model A contradiction has lower confidence. Scores remain uncalibrated.

Calibration experiment: `{"method": "sigmoid", "uncalibrated": {"multiclass_log_loss": 0.7444593953321728, "multiclass_brier_score": 0.41876655262672086, "ece_10_equal_width": 0.04553623313007148}, "calibrated": {"multiclass_log_loss": 0.7331450723226891, "multiclass_brier_score": 0.4182290025243347, "ece_10_equal_width": 0.08163436832180145}, "improved_both_metrics": true, "used_for_artifact": false}`. No calibration was applied to the frozen artifact.

## Feature ablations

| Feature set | Macro F1 | Contradiction recall | False contradiction |
|---|---:|---:|---:|
| bart_only | 0.5437 | 0.6936 | 0.3365 |
| bart_plus_embedding | 0.6795 | 0.6821 | 0.1808 |
| bart_plus_lexical | 0.6636 | 0.6185 | 0.1761 |
| bart_plus_embedding_plus_lexical | 0.6859 | 0.6416 | 0.1667 |
| all_aggregate | 0.6895 | 0.6416 | 0.1604 |
| all_minus_mismatch_flags | 0.6940 | 0.6532 | 0.1588 |

Ablations use each feature set's frozen hyperparameter search and raw argmax predictions; they do not inherit the selected Model A contradiction threshold. Coefficients in `feature_importance.json` are associations, not causes. Claim/evidence length and numeric-count coefficients should be treated as possible SciFact shortcuts if large.
Leading standardized coefficients by class: `{"CONTRADICTED": [["embedding_x_lexical", 0.5042622556686359], ["claim_character_count", 0.492655586497667], ["high_support_passage_count", -0.4688724157274381], ["claim_token_count", -0.4382146809887587], ["relevant_passage_count", 0.3777568500994143]], "INSUFFICIENT_EVIDENCE": [["claim_token_count", 0.5555344679627225], ["claim_character_count", -0.510080993947363], ["support_second", 0.50783421145037], ["negation_mismatch", -0.4841663875314953], ["lexical_min", -0.4458774816202518]], "SUPPORTED": [["high_support_passage_count", 0.7526540371728642], ["embedding_x_lexical", -0.6121748040049545], ["relevant_passage_count", -0.47013144352087893], ["passage_count", 0.3961088153918361], ["support_top_gap", 0.35849996693296315]]}`. Claim length terms are among the largest for contradiction and no-info, so dataset shortcut learning remains a concern.

## Previously inspected dev comparison

| System | Accuracy | Macro F1 | Contradiction precision | Recall | False contradiction | False support |
|---|---:|---:|---:|---:|---:|---:|
| rules | 0.3867 | 0.2649 | 0.0000 | 0.0000 | 0.0000 | 0.0100 |
| previous_incomplete_model_a | 0.7600 | 0.7569 | 0.7778 | 0.5600 | 0.0800 | 0.0400 |
| final_model_a_raw | 0.7733 | 0.7743 | 0.7391 | 0.6800 | 0.1200 | 0.0400 |
| final_model_a | 0.6733 | 0.6480 | 0.7778 | 0.2800 | 0.0400 | 0.0400 |
| final_model_b | 0.7600 | 0.7599 | 0.8378 | 0.6200 | 0.0600 | 0.0500 |

The raw completed-data Model A row is descriptive only. The frozen candidate is the 0.70 abstention row; the difference isolates the safety threshold's cost on this already inspected sample. No threshold was changed after viewing dev results.

## Transport, footprint, and limits

New collection: `{'embedding_requests': 167, 'remote_embedding_calls': 167, 'verifier_cache_hits': 8, 'verifier_requests': 354, 'remote_verifier_calls': 354, 'embedding_cache_hits': 4}`; quota events: `[]`. Historical request totals were not reconstructed.
Artifact: 3469 bytes; load 2.964 ms; prediction 0.0043 ms/example; memory probe: `{'baseline_bytes': 16580608, 'loaded_bytes': 114487296, 'delta_bytes': 97906688, 'method': 'fresh Windows process RSS before/after joblib load'}`.

This result does not establish cross-domain generalization or hallucination-detection accuracy. The next step is end-to-end shadow comparison against the unchanged rule verifier, followed by a separate cross-domain FEVER study.
