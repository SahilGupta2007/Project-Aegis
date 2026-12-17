# Project Aegis

Project Aegis is a research workbench for checking factual claims in LLM answers. It shows what the model asserted, which passages the verifier used, and why the rules supported a claim, contradicted it, or sent it for review. Aegis takes its name from the mythological shield.

## Live inspection screenshots

This local run returned `PASS` for one extracted authorship claim after local ONNX scored three retrieved Wikipedia passages. The graph shows how each passage contributed, and the Inspector shows the verdict and scores.

![Completed live inspection showing the answer, a supported claim, three Wikipedia passages, and the Inspector](docs/figures/aegis-live-inspection.png)

The same workspace before submitting a question.

![Live Graph workspace with the prompt input, example prompts, and evidence Inspector](docs/figures/aegis-live-workspace.png)

## Core features

- **Spatial Evidence Graph Studio.** Follow an answer through its extracted claims to the passages used to check them. Select a highlighted span in the answer or a claim node to open its evidence.
- **Inspector.** Read the selected passage, follow its source link, and see the entailment, contradiction, and neutral scores when available. The latency chart breaks down the inspection by phase.
- **Check in Wikidata.** Send a claim to the optional companion, which checks the entity, property, and value for supported relations. It covers authorship (P50), capitals (P36), and official opening dates (P1619). Entity ambiguity, missing values, and qualifiers can limit what the statement establishes.
- **History drawer.** Reopen or clear inspections saved in this browser.
- **Saved Demo.** Open 13 historical, developer-assisted records directly from the frontend. The demo uses bundled fixtures and makes zero API calls. See the offline quickstart below.

## Architecture and verification pipeline

```text
Prompt
  -> Groq answer generation and hybrid claim extraction (openai/gpt-oss-20b)
  -> Wikipedia MediaWiki Action API via HTTPX (list=search, prop=extracts)
  -> BGE embedding ranking or lexical overlap fallback
  -> Diversified passages across source articles
  -> Local ONNX NLI (model_quint8_avx2.onnx)
  -> Deterministic guards and verdict rules
  -> PASS / REVIEW / BLOCK + uncalibrated review priority
```

Hybrid extraction decomposes self-contained answers directly. For short answers that depend on the question, it uses only context supplied by the question and answer. Ambiguity can send an inspection to review.

The local verifier scores each eligible passage as an evidence premise against the claim as a hypothesis. The temporal guard checks whether the passage describes current or past officeholders. Conflicting passages can force review. The hedge guard checks the claim itself and considers whether any qualifying support is unhedged.

Hugging Face BGE is the default ranker. Set `AEGIS_EMBEDDING_PROVIDER=cloudflare` to use Cloudflare Workers AI BGE. If embedding ranking is unavailable, the local path can rank passages by lexical overlap and records the fallback in telemetry. The older hosted `facebook/bart-large-mnli` verifier is an explicit opt-in through `AEGIS_PRIMARY_VERIFIER=huggingface_legacy`. It requires hosted inference access.

Model A is a frozen logistic regression trained on SciFact features. It runs only as optional shadow telemetry with compatible legacy features. The rules alone decide the main verdict. Wikidata results are companion findings with their own provenance.

## Thresholds and verdict policy

| Control | Value | Effect |
| --- | --- | --- |
| Lexical relevance | `0.30` | Minimum claim-token overlap for an independent passage to enter local NLI, including on lexical fallback. |
| Evidence budget | `K = 3` by default | Select passages across articles before filling remaining slots from the same article. |
| Local ONNX entailment | `0.60` | Minimum support score, subject to the guards. |
| Local ONNX contradiction | `0.98` | Minimum contradiction score for a local block. |
| Request threshold | `0.75` by default | The slider can raise the blocking threshold above `0.98`. A lower setting leaves the local gate in effect. |

On the local path, extraction warnings or incomplete retrieval or verification take priority and yield `REVIEW`. Otherwise, a decisive contradiction that clears both blocking gates yields `BLOCK`. Unresolved factual claims yield `REVIEW`. The rules return `PASS` when all extracted factual claims have support or extraction finds no verifiable claim. The verdict concerns the claims checked against available evidence. NLI scores and review priority are uncalibrated.

## Datasets, evaluation, and limitations

| Evaluation | Slice | Saved result |
| --- | --- | --- |
| SciFact development comparison | 809 training records, 300 raw dev cases, 150 previously inspected dev cases | Model A macro F1 **64.80%** on the inspected 150. Rules macro F1 **26.49%**, accuracy **38.67%**. |
| FEVER A, gold-evidence transfer | 200 verifiable claims from a balanced, locked 300-case sample of the 19,998-case dev split | Model A **53.00%** accuracy, **59.67%** macro F1, **18.00%** contradiction recall. Rules **16.50%**, **24.09%**, and **0%**, respectively. |
| FEVER B, gold evidence and absence policy | All 300 locked cases, including 100 with no annotated evidence | Model A plus the absence policy **68.67%** accuracy and **63.34%** macro F1. The policy outputs insufficient evidence for those 100 without learned inference. |
| FEVERFact, claim extraction | 200 deterministic test cases and a fixed 40-case assistant qualitative audit | Aggregate counts, distributions, and metrics only. |

Model A stays in shadow mode because its contradiction recall fell from **38.73%** in SciFact training-fold evaluation to **18.00%** on FEVER A. The datasets and evidence protocols differ. Both experiments use supplied evidence, while live inspections query Wikipedia and the optional companion queries Wikidata. FEVER B measures the absence policy alongside the supplied-evidence results. The FEVERFact assistant ratings lack independent human annotation.

SNLI and MultiNLI were used upstream to train the DeBERTa NLI model. Aegis uses it without fine-tuning. Local NLI can still produce false entailments, and the current live pipeline has yet to be formally re-evaluated end to end. The inspected SciFact dev scores are a development comparison. [Evaluation protocols and results](docs/EVALUATION.md) · [Local NLI experiment](docs/LOCAL_NLI_EXPERIMENT.md) · [Executed EDA notebook](notebooks/Project_Aegis_EDA.ipynb) · [Notebook reproducibility](notebooks/README.md)

## Local setup

### Offline demo

From the repository root in PowerShell:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173/?demo=structured>. No backend or credentials are required.

### Live inspection

Use Python 3.13 and Node.js 24 for the tested setup. In a terminal at the repository root:

```powershell
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-runtime-lock.txt
.venv/Scripts/python -m pip install -r requirements-local-nli.txt
.venv/Scripts/python -m scripts.download_local_nli
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Fill in `GROQ_API_KEY` and replace the contact placeholder in `WIKIMEDIA_USER_AGENT`. The default model is `GROQ_MODEL=openai/gpt-oss-20b`. For Hugging Face embeddings, configure `HF_TOKEN`. For Cloudflare, select `AEGIS_EMBEDDING_PROVIDER=cloudflare` and set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`. Keep these values in the backend environment.

The downloader fetches the pinned INT8 quint8 AVX2 export of `cross-encoder/nli-deberta-v3-xsmall` and checks its size and hash. It stores `onnx/model_quint8_avx2.onnx` (83.3 MiB, 87.4 MB) and the tokenizer files under the pinned revision directory in `backend/.local_models/`. An AVX2-capable CPU is required. The weights stay out of Git. [Model manifest](backend/app/local_nli_manifest.json)

After saving `backend/.env`, start the API from `backend/`:

```powershell
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal at the repository root:

```powershell
cd frontend
npm install
if (!(Test-Path .env)) { Copy-Item .env.example .env }
npm run dev
```

Open <http://127.0.0.1:5173/>. The frontend template sets `VITE_API_BASE_URL=http://localhost:8000`. The backend allows the `localhost:5173` and `127.0.0.1:5173` HTTP origins by default. Update `ALLOWED_ORIGINS` if the frontend origin changes.

- `GET /api/health` reports provider and feature status.
- `POST /api/guardrail/inspect` runs the main inspection with local ONNX by default.
- `POST /api/guardrail/inspect-structured` runs the companion when `AEGIS_STRUCTURED_VERIFICATION_ENABLED=true`. [Companion setup and limits](docs/STRUCTURED_VERIFICATION_V1.md)

### Checks

From `frontend/`:

```powershell
npm run lint
npm test -- --run
npm run build
```

Vitest passes **36 tests across 8 suites**. From `backend/`, install the full test lockfile and run:

```powershell
.venv/Scripts/python -m pip install -r requirements-lock.txt
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
```

## Repository structure

```text
backend/
  app/                 API, retrieval, and verification
  benchmarks/          Evaluation code
  benchmark_results/   Frozen reports and bundled fixtures
  scripts/             Model setup and evaluation commands
  tests/               Backend tests
frontend/
  src/                 React workspace and Saved Demo
  tests/               Browser tests
notebooks/
  Project_Aegis_EDA.ipynb
docs/
  EVALUATION.md
research/              Evidence-review worksheet and instructions
LICENSE
```

## Data provenance and licenses

- **SciFact.** Claims and evidence annotations are CC BY 4.0. Abstracts are ODC-By 1.0. Upstream code is Apache-2.0. [License notes](LICENSE_NOTES.md)
- **FEVER.** Evidence from the released Wikipedia archive retains the applicable article terms, with a CC BY-SA 3.0 fallback in the release terms. [Third-party notices](THIRD_PARTY_NOTICES.md)
- **FEVERFact.** The inspected upstream repository stated no dataset license. Raw text, gold claims, predictions, and audit rows stay local. [Evaluation record](docs/EVALUATION.md)

Project Aegis code is MIT-licensed. [MIT license](LICENSE)
