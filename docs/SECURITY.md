# Configuration, security, and privacy

## Secrets and deployment boundary

`backend/.env.example` lists all current backend settings. Real `.env` files are ignored; examples contain blank credentials/placeholders. Never commit or display tokens. The frontend needs only `VITE_API_BASE_URL`; Vite embeds it publicly. No backend key belongs in a `VITE_` setting. Health exposes configuration booleans/status, model names, bounds, and safe observations, not token values. Logs omit prompts, evidence, provider raw bodies, authorization, and query-bearing HTTPX request logs.

The serving API has no authentication or per-user credit quota. CORS is not authentication; non-browser callers can still reach it. Before public exposure, add platform access control/rate limits and provider spending limits. The process concurrency cap is resource protection, not abuse prevention. Do not send confidential data without reviewing Groq/HF/Cloudflare/Wikimedia data handling: prompt/answer go to Groq, claim queries to Wikipedia, evidence/claims to the selected embedding provider, and evidence/claims to HF BART when legacy mode is selected. Companion requests send structured lookup queries to Wikidata.

## Authoritative configuration

Environment overrides `backend/.env`, which resolves relative to the app, not the caller's home directory. Do not change frozen model/feature settings to chase quota or performance.

| Setting | Default | Meaning |
| --- | --- | --- |
| `GROQ_API_KEY` | empty | Live generation/extraction credential |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Frozen generation/extraction model |
| `HF_TOKEN` | empty | Remote inference credential |
| `AEGIS_PRIMARY_VERIFIER` | local_onnx | Set to huggingface_legacy to explicitly select the previous hosted verifier |
| `AEGIS_STRUCTURED_VERIFICATION_ENABLED` | false | Enables the separate on-demand Wikidata companion using the primary API access boundary |
| `AEGIS_EMBEDDING_PROVIDER` | `huggingface` | Selects `huggingface` or `cloudflare`; only embedding calls switch |
| `CLOUDFLARE_ACCOUNT_ID` | empty | Required only for Cloudflare embeddings; 32 hexadecimal characters |
| `CLOUDFLARE_API_TOKEN` | empty | Required only for Cloudflare embeddings; never exposed to the frontend |
| `CLOUDFLARE_EMBEDDING_MODEL` | `@cf/baai/bge-small-en-v1.5` | Fixed trusted Workers AI model |
| `CLOUDFLARE_EMBEDDING_POOLING` | `mean` | Explicit `mean` or `cls`; pooling methods are not interchangeable |
| `HF_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Frozen relevance model |
| `HF_EMBEDDING_DIMENSION` | 384 | Validated vector dimension |
| `HF_NLI_MODEL` | `facebook/bart-large-mnli` | Frozen binary evidence-support model |
| `HF_EMBEDDING_URL` | empty | Optional trusted server-operator HTTPS override |
| `HF_NLI_URL` | empty | Optional existing true three-way NLI endpoint; changes signal compatibility, shadow skips |
| `HF_NLI_LABEL_MAP` | `{}` | Only explicitly documented aliases for an optional endpoint |
| `BACKEND_ENV` | development | Environment identification; not an authentication switch |
| `LOG_LEVEL` | INFO | Logging verbosity; HTTPX query logs remain suppressed |
| `ALLOWED_ORIGINS` | localhost/127.0.0.1:5173 | Comma-separated exact HTTP(S) origins, no wildcard, path, or credentials |
| `REQUEST_TIMEOUT_SECONDS` | 20 | Per remote call, bounded to 60 |
| `EVIDENCE_TIMEOUT_SECONDS` | 8 | Wikipedia call, bounded to 30 |
| `INSPECTION_TIMEOUT_SECONDS` | 90 | Overall cancellation deadline, bounded to 180 |
| `MAX_CLAIMS` | 10 | Claim cap, max 12 |
| `MAX_EVIDENCE_PER_CLAIM` | 3 | Selected passage cap, max 4 |
| `MAX_CONCURRENCY` | 6 | Outbound concurrency per process, max 16 |
| `MAX_ACTIVE_INSPECTIONS` | 4 | Active requests per process, max 16; overflow gets 429 |
| `WIKIMEDIA_USER_AGENT` | ProjectAegis/0.1 | Replace example placeholder with real project contact; printable ASCII only |
| `RISK_MODEL_PATH` | empty | Legacy optional coefficient-only research risk ranking; leave disabled |
| `AEGIS_LEARNED_VERIFIER_MODE` | off | Only off/shadow; never production decision mode |
| `AEGIS_LEARNED_MODEL_PATH` | `benchmark_results/scifact_final_verifier/model_a_frozen.joblib` | Internally trusted artifact; relative to backend |
| `VITE_API_BASE_URL` (frontend) | empty in code; local example localhost:8000 | Public backend origin, set at build time for deployment |

Legacy `WIKIPEDIA_USER_AGENT` is accepted as an alias, not another required setting. Endpoint overrides are privileged configuration, not user request parameters; HTTPS/no embedded credentials validation does not replace operator trust. No arbitrary user URL is fetched. Wikipedia host is fixed and redirects rejected; no scraping or robot-policy bypass is implemented.

## API and resource controls

Pydantic rejects unknown fields, empty/oversized prompts, nonfinite/out-of-range thresholds, and oversized context. Actual POST bodies, including chunked transfer, are limited to 80,000 bytes before JSON parsing. Remote JSON is capped at 2 MB. Evidence snippets, answers, claims, claim counts, and concurrency are bounded. Generation/provider failures return controlled error codes and correlation IDs without stack traces or raw upstream text. Extraction has a bounded controlled retry; research runner pacing is separate from production behavior.

`GET /api/health` returns 200 for a running service, even when credentials/providers are degraded. It does not make paid/expensive inference calls. `providers` is configuration-only. `provider_observations` stores the last actual provider result with UTC time: healthy for successful use, unavailable for missing configuration/401/403, degraded for other failures. Unused providers are not called healthy. The selected embedding provider/model/pooling/dimension are visible without credentials. Observations are process-local, may be stale, reset on boot, and are not readiness certification. There is no public config-dump route.

Retrieval 403/timeouts appear explicitly in inspection telemetry. No retrieved evidence yields insufficient evidence and REVIEW, not contradiction. Failed embeddings skip BART in legacy mode. The local primary path records the failure and ranks the existing evidence by lexical overlap. Eligible independent passages still need a successful ONNX inference and the frozen rule gates. Cloudflare daily allocation code 3036 stops without retry; transient Wikipedia and Cloudflare transport failures and HTTP 429/502/503/504 can receive up to two retries with jitter. A Retry-After longer than three seconds stops the request. Logs record the exception type and a fixed summary without raw exception text. No automatic paid fallback exists. Inputs retain the existing 1,200-character bound and reject obviously overlong (>512 whitespace-token) text; precise model tokenization remains provider-enforced and may reject denser inputs without local truncation. The existing request-local text deduplication avoids repeated embeddings without retaining private text across requests. Shadow cannot invent missing signals: no evidence, failed relevance/support signals, Cloudflare-derived embedding scores, incompatible remote semantics, or a missing model produce a skip/degraded diagnostic. Provider degradation is not a fabricated learned verdict. Extraction uncertainty overrides contradiction-based BLOCK; learned shadow is attached only after production aggregation.

## Artifact trust and dependencies

Joblib/pickle-format artifacts are not generally safe. The shadow adapter accepts only the pinned internal bytes (SHA-256 `78fae3b363e1aa925ab7dbcdeb4b0a7870416f416c8b7d34ff8cd2a759fb58f1`) before deserializing and checks schema/order/classes/threshold/training/version metadata afterward. Never accept uploads or arbitrary model paths from API users. The service continues using rules if validation/import/load fails. The base dependency set excludes the separately provisioned local neural runtime. Optional scikit-learn imports also increase RSS and must be provisioned deliberately.

## Browser history

History is localStorage only, capped at 100 inspection entries, with corruption/old optional-field handling and a clear-history action. It stores full answers/evidence, unencrypted, on that browser origin. Selecting history does not send it to the backend; only a new inspection sends the entered prompt/threshold. Clear history on shared devices. React escapes text, evidence links accept HTTPS only, and external links use noopener/noreferrer. Browser extensions or compromised same-origin scripts could still access localStorage.

## Audit scope

Release checks inspected tracked env files, the working tree/artifacts/frontend bundle, and available Git history for likely token signatures without printing credentials. Real backend tokens were found only in the intentionally ignored local `backend/.env`. Pattern scanning is not a guarantee that every possible secret format is detected. Dependency auditing is point-in-time; keep security updates deliberate and rerun validation without altering frozen decision behavior.
