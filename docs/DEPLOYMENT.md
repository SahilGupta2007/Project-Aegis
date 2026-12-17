# Deployment: Render API + Vercel dashboard

This is the primary recommended path, not a multi-cloud abstraction. No account/resource is created by repository commands. Configuration/boot/build are validated locally; hosted provider access must still be checked after deployment. Review [security controls](SECURITY.md) before exposing a credit-consuming unauthenticated API.

## 1. Prepare the repository

Keep credentials, datasets, caches, raw predictions, and text-bearing audit rows ignored. Small aggregate results and the trusted frozen Model A are included; publication must follow a secret audit and confirmation that exposed tokens were revoked. Python 3.13.13 and Node 24 are the validated versions. Select a source-code distribution license before presenting the repo as licensed open source; see [license notes](../LICENSE_NOTES.md).

## 2. Render backend

Import the repository as a Render Blueprint using root `render.yaml`, or create a Python web service with:

| Setting | Value |
| --- | --- |
| Root directory | `backend` |
| Python version | `3.13.13` via `PYTHON_VERSION` |
| Build command | `pip install -r requirements-runtime-lock.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --limit-concurrency 32 --timeout-keep-alive 5` |
| Health-check path | `/api/health` |
| `BACKEND_ENV` | `production` |
| `AEGIS_LEARNED_VERIFIER_MODE` | `off` |

Set `GROQ_API_KEY`, an honest `WIKIMEDIA_USER_AGENT` with real contact, and `ALLOWED_ORIGINS=https://your-dashboard.vercel.app` (exact origin, no wildcard/path/trailing slash). The existing Blueprint also lists `HF_TOKEN` for the optional hosted paths. Keep credentials out of YAML and leave `RISK_MODEL_PATH` empty. Review timeout, claim, and concurrency defaults in `.env.example`.

The primary verifier defaults to `AEGIS_PRIMARY_VERIFIER=local_onnx`. The existing Blueprint installs only the base runtime. Provision `requirements-local-nli.txt` and the pinned model separately on compatible AVX2 hardware, following the [model setup instructions](LOCAL_NLI_EXPERIMENT.md). Missing runtime files or dependencies can lead to REVIEW. A host must be checked for memory headroom with the model loaded. Formal end-to-end validation of the promoted pipeline has not been rerun. To explicitly select the old hosted path, set `AEGIS_PRIMARY_VERIFIER=huggingface_legacy` and provision `HF_TOKEN`.

For optional Cloudflare ranking, configure `AEGIS_EMBEDDING_PROVIDER=cloudflare`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN`. The local primary path falls back to lexical ranking after an embedding provider failure and records both in inspection telemetry. [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)

After boot, check `https://your-api.onrender.com/api/health`, `/openapi.json`, and `/docs`. Configured credentials are not provider availability. Perform one controlled inspection to observe actual statuses. A 403 from Wikimedia requires operator/provider resolution, not spoofing/proxy bypass. Do not demonstrate live PASS/BLOCK as factual verification when retrieval is unavailable.

The Render command/monorepo/health configuration follows the official [FastAPI guide](https://render.com/docs/deploy-fastapi), [Blueprint reference](https://render.com/docs/blueprint-spec), and [health-check semantics](https://render.com/docs/health-checks). Pricing/free availability/cold starts are provider-controlled; no free perpetual SLA or paid provisioning is promised.

### Optional trusted shadow provisioning

Default off is safe and works without research dependencies/artifacts. To enable shadow intentionally, use `pip install -r requirements-shadow.txt` and set `AEGIS_LEARNED_VERIFIER_MODE=shadow`. The checked-in frozen artifact is available at the default repository-relative path; an explicitly configured path must still point only to trusted internal bytes. Do not remove its hash checks, train a substitute, or load an uploaded model. Keep scikit-learn exactly 1.9.1. Missing optional dependencies/artifact yield degraded shadow diagnostics; production rules still work.

The 3,469-byte classifier is tiny, but scikit-learn/Python imports added ~73 MiB in a development probe. Use one worker and check actual hosted RSS and concurrency headroom before increasing load. Historical ~124 MiB development RSS is not a production load-test guarantee.

## 3. Vercel frontend

Keep `AEGIS_LOCAL_NLI_ENABLED=false` unless you need the historical loopback diagnostic in development. The flag is independent of primary ONNX verification. `AEGIS_STRUCTURED_VERIFICATION_ENABLED=true` enables the separate Wikidata companion using the same access boundary as the main inspection API. Leave it off on a public service without access controls.

Import the same repository with root directory `frontend`, framework Vite, Node 24, install `npm ci`, build `npm run build`, output `dist`. `frontend/vercel.json` already defines build/output/security headers. Set **only** `VITE_API_BASE_URL=https://your-api.onrender.com` for the intended deployment environment. Never put backend tokens into Vercel frontend variables. Vite embeds variables at build time: rebuild after changing the API origin.

Deploy, add the exact Vercel production origin to backend CORS, and verify a browser inspection. Preview deployment origins are not implicitly trusted; allow only deliberate exact origins. Instructions follow [Vercel's Vite guide](https://vercel.com/docs/frameworks/frontend/vite) and [Vite's environment semantics](https://vite.dev/guide/env-and-mode).

## 4. Hosted acceptance check

Verify health/config vs last observations, OpenAPI, CORS from the actual dashboard origin, no backend secrets in the public bundle, provider errors, clear history, and mobile use. Rule PASS/BLOCK/REVIEW remains authoritative; shadow disagreement is observational. Resolve retrieval availability before presenting successful end-to-end factual verification. Add platform authentication/rate limits/spending limits before public traffic. No deployment was performed or cloud API credentials requested during this pass.

## Local production-command rehearsal

From `backend`, install the runtime lock into an isolated environment, set `AEGIS_LEARNED_VERIFIER_MODE=off`, and run:

```powershell
.venv/Scripts/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --limit-concurrency 32 --timeout-keep-alive 5
```

Check `/api/health`, `/openapi.json`, `/docs`, then Ctrl+C. Frontend production rehearsal: set a non-local `VITE_API_BASE_URL` in the build environment, run `npm ci`, `npm run build`, then `npm run preview`. Do not use localhost as the hosted bundle's API origin.

Railway or another managed Python service can use the same backend build/start/health settings; this alternative has not been validated/deployed here. Docker is not required.
