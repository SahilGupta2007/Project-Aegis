# FEVER evaluation A

Completed: 300/300. Full-sample metrics: available.

Method: Gold FEVER evidence; SUPPORTS/REFUTES only; Model A may abstain.

Macro metrics for A average SUPPORTS and REFUTES only, with abstentions counted as errors. B includes NEI resolved by explicit absence policy, so its aggregate cannot measure retrieval or three-class model transfer.

```json
{
  "count": 200,
  "accuracy": 0.53,
  "macro_precision": 0.9036082474226804,
  "macro_recall": 0.53,
  "macro_f1": 0.5967005076142132,
  "per_class": {
    "SUPPORTED": {
      "precision": 0.9072164948453608,
      "recall": 0.88,
      "f1": 0.8934010152284264,
      "support": 100
    },
    "CONTRADICTED": {
      "precision": 0.9,
      "recall": 0.18,
      "f1": 0.3,
      "support": 100
    }
  },
  "confusion_matrix": {
    "SUPPORTED": {
      "SUPPORTED": 88,
      "CONTRADICTED": 2,
      "INSUFFICIENT_EVIDENCE": 10
    },
    "CONTRADICTED": {
      "SUPPORTED": 9,
      "CONTRADICTED": 18,
      "INSUFFICIENT_EVIDENCE": 73
    }
  },
  "false_contradiction_rate": 0.02,
  "false_support_rate": 0.09,
  "abstention_rate": 0.415,
  "gold_evidence_abstention_rate": 0.415
}
```

Provider accounting: `{'embedding_requests': 200, 'verifier_requests': 228, 'embedding_cache_hits': 2, 'verifier_cache_hits': 0, '429s': 0, '402s': 0, 'provider_failures': 17, 'retry_requests': 15, 'rate_limit_wait_seconds': 0.0, 'events': [{'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}, {'stage': 'verifier', 'code': 'timeout', 'retry_after_seconds': None, 'headers': {}}], 'completed_examples': 300, 'remaining_examples': 0, 'last_updated_utc': '2026-10-07T12:08:38.344271+00:00', 'transient_retry_wait_seconds': 36.0}`. Model scores are uncalibrated.
