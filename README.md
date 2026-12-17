# Project Aegis v0.2 — Research Preview

**Evidence-grounded LLM reliability and observability. Experimental findings are not production reliability guarantees.**

Aegis turns an answer into inspectable claims, evidence, verification signals and explicit uncertainty. Its React dashboard separates the authoritative rule decision from optional learned, local-NLI and structured-data research findings.

> **Start with the offline demonstration:** `cd frontend`, `npm ci`, `npm run dev`, then open **http://127.0.0.1:5173/?demo=structured**. It needs no backend, credentials, model download or healthy Wikidata API. Every displayed result is explicitly a saved historical, developer-assisted record—not a fresh check or independent accuracy measurement.

![Saved research demonstration in the v0.2 dashboard](docs/figures/research_preview_desktop.png)

## 1. Motivation

A confident answer can still be unsupported. Aegis exposes what was asserted, which evidence was selected, which method produced a finding, and why it supported, contradicted or abstained. Missing evidence is not contradiction; semantic similarity is not truth. Scores are uncalibrated diagnostics.

This is a research prototype with documented failure cases. It is **not a production-ready fact-checking system**.

## 2. Architecture and authority

```mermaid
flowchart TD
    UI[React evidence console] --> G[Groq generation]
    G --> X[Frozen hybrid atomic claim extraction]
    X --> W[Wikipedia evidence retrieval]
    W --> E[Embedding ranking or local lexical fallback]
    E --> N[Local CPU ONNX three-way NLI]
    N --> R[Authoritative deterministic rules]
    E -. explicit legacy setting .-> B[Hosted HF verifier]
    B --> R[Authoritative deterministic rules]
    R --> V[Production PASS / BLOCK / REVIEW]
    B -. compatible existing signals only .-> A[Frozen Model A: shadow telemetry]
    UI -. optional companion request .-> D[Wikidata exact entity/property/value checks]
    D --> EX[Separate companion findings]
    F[Saved historical structured fixtures] --> DEMO[Offline research demonstration]
    V --> UI
    A --> UI
    EX --> UI
    DEMO --> UI
```

**Deterministic rules control PASS/BLOCK/REVIEW.** The default rules use local ONNX evidence scores. Learned shadow, Wikidata companion findings, and saved demonstrations are separate. Extraction uncertainty still yields REVIEW.

## 3. Key capabilities

- **Hybrid extraction:** STANDARD decomposition for self-contained answers; narrow CONTEXTUAL reconstruction of short answers using only explicit prompt + answer content. Ambiguity abstains.
- **Evidence inspection:** claim text, exact passages, source links, provider failures, scores and latency.
- **Shadow comparison:** frozen Model A reuses compatible production features without additional remote calls. Disagreement is not accuracy.
- **Primary local verification:** Groq + Wikipedia + quantized CPU ONNX NLI. If embedding ranking fails, Aegis ranks the retrieved passages by lexical overlap and records the provider failure and fallback.
- **Structured verification:** P50 authorship, P36 capital and P1619 official opening. Exact QIDs, ranks, qualifiers, date precision and reference records are visible. Missing values never imply falsehood.
- **Offline presentation:** thirteen saved assisted structured examples, distinct from live inspection. No automatic fixture fallback when live providers fail.
- **Explainable diagnostics:** explicit backend reasons map to readable categories; unknown reasons display **Reason unavailable**. Explanations are not inferred from high scores.

The existing dark dashboard, claim inspector, latency chart, provider diagnostics, threshold slider and local history are retained.

## 4. Dataset usage and provenance

| Resource | Role in Aegis | Frozen local slice / boundary |
| --- | --- | --- |
| [SciFact](https://github.com/allenai/scifact) | Numerical feature training and development of Model A; local NLI policy development | 809 training records; 150 previously inspected dev cases are not an unbiased final test |
| [FEVER](https://fever.ai/) | Cross-domain verification evaluation, never Model A training | Locked 300 dev cases: 100 supports, 100 refutes, 100 NEI. Primary gold-evidence transfer uses 200 S/R cases |
| [FEVERFact](https://github.com/aic-factcheck/claim_extraction) | Atomic extraction benchmarking and analysis | Same 200 deterministic test cases; separate 40-case assistant qualitative review, not independent human annotation |
| Wikipedia | Live textual evidence | Retrieval outcomes differ from gold benchmark evidence |
| Wikidata | Structured statements | Exact entity/property/value membership, not independent proof of truth |

FEVER NEI has no annotated gold supporting/refuting evidence. Its empty-evidence diagnostic is **not a retrieval benchmark**. The FEVER release and selected distributions are distinguished in the notebook. Raw data, caches and most prediction traces remain ignored; see [license notes](LICENSE_NOTES.md) and [evaluation protocols](docs/EVALUATION.md). The FEVERFact source repository did not state a dataset license in the frozen research metadata; raw source text is not redistributed here.

## 5. Executed EDA notebook

Open [Project_Aegis_EDA.ipynb](notebooks/Project_Aegis_EDA.ipynb): **36 cells, 16 executed code cells, 13 embedded figures**, using real saved project data. It examines class distributions, missingness, duplicate records, claim/evidence lengths, outliers, evidence-set structure, Model A features/correlations and extraction complexity.

The notebook validates frozen IDs, label mappings, feature order and the completed SciFact feature-matrix hash. It performs no training or remote inference. Correlations do not establish causality; numerical similarity is not a factuality probability.

[EDA setup and reproducibility requirements](notebooks/README.md) keep pandas/Matplotlib/Jupyter separate from backend runtime dependencies. The executed notebook is viewable on GitHub. Full re-execution requires the documented ignored datasets and frozen raw signals; missing files produce concrete errors, not synthetic substitutes.

## 6. Trained versus upstream models

| Component | What Aegis did |
| --- | --- |
| Model A, multiclass Logistic Regression | Trained on 809 SciFact numerical feature records; frozen contradiction abstention threshold **0.70**, explicitly uncalibrated; shadow-only |
| DeBERTa `cross-encoder/nli-deberta-v3-xsmall` | Pretrained upstream; used without local fine-tuning. Pinned revision and quantized ONNX download hashes are documented |
| Groq generation/extraction, BGE embeddings, BART support | Remote pretrained services; not trained by Aegis |

Local NLI policy thresholds remain **entailment 0.60 / contradiction 0.98 / lexical relevance 0.30**. They are distinct from BART semantics and Model A's threshold. Model A's HF-trained feature distribution is not assumed compatible with Cloudflare embeddings; shadow inference skips incompatible features.

## 7. Verification methods and limits

**Primary rules:** local NLI evaluates an evidence premise and claim hypothesis. The frozen policy uses entailment 0.60, contradiction 0.98, and lexical relevance 0.30, with abstention on incomplete inference, conflicting signals, or qualified sources. The request slider can raise the blocking gate above 0.98. The default path does not require hosted verifier credits.

**Research boundaries:** local NLI scores are uncalibrated. The model can yield high-confidence false entailments, including temporal association and national/state-capital errors. Formal evaluation of the promoted end-to-end pipeline and its lexical fallback has not been rerun. Earlier HF BART results apply to the legacy pipeline, and the gold-evidence ONNX figures below apply to the frozen experiment. [Experiment](docs/LOCAL_NLI_EXPERIMENT.md) · [Historical live validation](docs/LOCAL_NLI_LIVE_VALIDATION.md).

**Optional hosted legacy verifier:** set `AEGIS_PRIMARY_VERIFIER=huggingface_legacy` to use the previous HF adapter. Hosted BART requires inference credits and previously returned HTTP 402. Existing HF results and Model A comparisons describe that historical configuration.

**Experimental Wikidata:** supports only narrow parser patterns. Automatic entity resolution can abstain; the picker allows explicitly selected QIDs. Different listed values are not a closed-world proof of contradiction. Exact positive statements can contradict explicit negation. References can be absent or import-only; attached references are not independently checked. [Method and setup](docs/STRUCTURED_VERIFICATION_V1.md).

## 8. Reproducible demonstration

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173/?demo=structured**, or choose **SAVED RESEARCH DEMONSTRATION**. No backend is required. Choose a record and inspect its claim, developer-selected entity/QID, property, value, qualifiers, statement link, reference status and explanation.

| Demonstration | Saved structured finding |
| --- | --- |
| Pride and Prejudice / Jane Austen, P50 | Support from structured data; import-only references disclosed |
| Same authorship explicitly negated | Contradicted by an applicable positive statement |
| Canberra / Australia, P36 | Support from the exact country-capital statement |
| Sydney / Australia versus New South Wales | Country claim insufficient; state relation supported |
| Eiffel Tower official opening, P1619 | Year 1889 matches; two stored dates differ on the day, so no unique opening day is claimed |
| Hamlet opening / missing P1619 | Insufficient structured evidence |

The thirteen saved cases contain **5 support, 2 contradiction, 6 insufficient** findings. These are demonstration counts, **not independent verification accuracy**. Historical retrieval timestamps were not captured and are explicitly missing. No fixtures are silently substituted into live responses.

The same saved policy can be replayed from `backend` with `.venv/Scripts/python -m scripts.report_structured_verification --demo`; no external request is needed.

## 9. Actual evaluation findings

| Frozen protocol | Observed result | Important limit |
| --- | --- | --- |
| Model A, SciFact selected training-fold operating point, 809 records | Macro F1 65.67%; contradiction precision 69.79%, recall 38.73%; false contradiction 4.56% | Training-fold protocol, not cross-domain production reliability |
| Model A, FEVER gold-evidence S/R, 200 claims | Accuracy 53%; contradiction recall 18%; support recall 88%; abstention 41.5% | Domain-sensitive; keep shadow-only |
| Local ONNX policy, FEVER gold-evidence S/R, 200 claims | Contradiction precision 98.36%, recall 60%; support recall 55%; false contradiction 1% | Gold evidence; noisy live retrieval can fail differently |
| Structured automatic validation, fixed 30 cases | **0/30 completed because Wikimedia returned sustained maxlag** | Reliability/precision/accuracy unmeasured; do not retry during this preview sprint |
| User-assisted structured validation, same 30 | **Unmeasured**; no recorded user-selected QIDs | Older developer-assisted demonstrations were not substituted |
| Existing local-NLI comparison, same 30 claims | 8 support, 2 contradiction, 20 abstentions; 10 decisive outputs matched developer-authored expectations | Small descriptive set, not independent human validation or a completed structured comparison |

Protocols and label averaging differ; these rows are context, not a controlled ranking. FEVERFact lexical F1 is not semantic accuracy. V1/full V2 lost too much extraction coverage; the final hybrid retains Baseline-style standard extraction plus narrow V2 contextualization. The 40-case qualitative review was assistant-produced.

[Structured validation report](backend/benchmark_results/structured_verification/evaluation_final/validation_report.md) · [FEVER report](backend/benchmark_results/fever_cross_domain/cross_domain_report.md) · [SciFact report](backend/benchmark_results/scifact_final_verifier/final_report.md).

## 10. Known limitations

- Local NLI can produce false support even at high scores; current expected-failure tests remain visible.
- Structured verification covers only three relation types and often requires entity disambiguation. Its frozen automatic evaluation remains blocked at 0/30.
- The legacy HF BART option requires its own hosted inference access. Embeddings are relevance signals.
- Groq and Cloudflare have free-tier quotas; this is not unlimited free operation.
- Uncalibrated scores, incomplete evidence, conservative abstention and possible dataset-shortcut features limit generalization claims.
- The [independent evidence worksheet](research/evidence_quality_review.csv) is blank and ready for future review; independent evaluation has **not** occurred.
- Browser history contains complete inspections locally, unencrypted; clear it on shared devices. No new collection of private prompts is introduced.
- A locally measured sub-1-GiB process is not proof that a 512-MiB hosting plan or concurrent production load is suitable.

## 11. Local setup and checks

### Offline presentation only

Use the frontend commands in section 8. A production build can also present the static demonstration: `npm run build`, then `npm run preview`; open the displayed URL with `?demo=structured`. Static demonstration availability does not enable any experimental backend endpoint.

### Optional live local workspace

Use the project-local environment (the tested baseline uses Python 3.13.13 and Node 24). Never overwrite an existing `.env` or put secrets into frontend `VITE_` values.

```powershell
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-runtime-lock.txt
.venv/Scripts/python -m pip install -r requirements-local-nli.txt
.venv/Scripts/python -m scripts.download_local_nli
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Configure legitimate provider credentials/contact locally; never commit .env.
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend, from another terminal at repository root:

```powershell
cd frontend
npm ci
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# VITE_API_BASE_URL=http://127.0.0.1:8000
npm run dev
```

Select **LIVE INSPECTION**. The main console calls `/api/guardrail/inspect` with `AEGIS_PRIMARY_VERIFIER=local_onnx` as the backend default. The optional download command provisions the pinned local model. If the model or runtime is unavailable, factual verification may yield REVIEW. Use `AEGIS_EMBEDDING_PROVIDER=cloudflare` and the documented Cloudflare settings to enable that ranker.

Enable the Wikidata companion with `AEGIS_STRUCTURED_VERIFICATION_ENABLED=true`. It serves `/api/guardrail/inspect-structured` on demand, respects Wikimedia maxlag and rate limits, and supports supplied claims without a Groq call. The historical diagnostic routes still require development configuration and loopback. The primary path does not require `AEGIS_LOCAL_NLI_ENABLED`. [Deployment and provisioning notes](docs/DEPLOYMENT.md)

Backend validation (install existing `requirements-lock.txt` for the complete test environment):

```powershell
cd backend
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m pip check
```

Frontend: `npm run lint`, `npm test`, `npm run build`. Tests use mocks/saved records, not inference quota. See [v0.2 delivery validation](docs/RESEARCH_PREVIEW_V0_2.md) for actual outcomes, explanations, screenshots and limitations. [Security](docs/SECURITY.md), [deployment reference](docs/DEPLOYMENT.md) and [API configuration](backend/.env.example) remain available; this sprint performs no deployment.

## 12. Future research and repository map

The next research activity can use the ready-to-review [evidence worksheet and instructions](research/README.md) for independent source-level annotation. It is not a recommendation to retune thresholds, add providers or retrain a model. Frozen results remain research evidence.

| Location | Contents |
| --- | --- |
| `backend/app/` | Production pipeline and opt-in experimental services |
| `backend/tests/` | Offline tests, including authority and endpoint isolation |
| `frontend/src/` | Live workspace, saved demonstration, evidence explanations and local history |
| `backend/benchmarks/`, `backend/scripts/` | Reproducible research tools; no implicit benchmark calls from UI |
| `backend/benchmark_results/` | Frozen reports, metadata, curated public fixtures and Model A artifact |
| `notebooks/` | Executed EDA and optional analysis dependencies |
| `research/` | Blank evidence-review worksheet and annotation guidance |
| `docs/` | Methods, validation, security and setup documentation |

Project Aegis source code is available under the [MIT license](LICENSE). See the [third-party notices](THIRD_PARTY_NOTICES.md) for evidence, dataset, model, and dependency attribution.
