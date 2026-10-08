# Local verification — 2026-09-17

Historical record. The current release checks are in [docs/RELEASE_VALIDATION.md](docs/RELEASE_VALIDATION.md). Older test counts/provider requirements below are not the current deployment contract.

Historical second-audit record. The 2026-09-18 integration pass and current results are in [LIVE_INTEGRATION.md](LIVE_INTEGRATION.md): 100 backend tests, 7 frontend tests, live shared binary entailment, and an unresolved Wikimedia robot-policy block. The older dedicated-endpoint requirement below is superseded; three-way NLI is now optional.

Executed in Windows PowerShell with Python 3.13.13 and Node 24.14.0. These are implementation checks, not claims about factual detection accuracy.

| Check | Result |
| --- | --- |
| `backend/.venv/Scripts/python -m pytest -q` from `backend` using `.venv/Scripts/python` | 64 passed |
| Backend `ruff check .` | Passed |
| Backend `ruff format --check .` | 17 files already formatted |
| Frontend `npm run lint` | Passed, zero lint warnings |
| Frontend `npm test` | 3 passed |
| Frontend `npm run build` | Passed, TypeScript + Vite production output |
| Frontend `npm audit` after dependency update | Zero reported vulnerabilities |
| Browser: live API inspection | Groq structured generation succeeded; evidence HTTP 403 correctly produced REVIEW |
| Browser: mocked contradiction inspection | Evidence, NLI values, mismatch flags, expanded claim and technical metadata rendered |
| Browser: history | Persisted through reload, restored stored result, cleared successfully |
| Browser: 390px mobile | No page-level horizontal overflow; history table scrolls within its container |
| Browser: degraded verifier | REVIEW and provider timeout information displayed |
| Browser: production preview | Built assets, chart chunk, typed response, and verdict rendered without uncaught page errors |
| Research feature export/input round trip | Passed using test fixtures; no model trained |
| Research metric formula checks | Passed on known arrays; no benchmark scores reported |
| `.env` exclusion | Backend/frontend `.env` and test artifacts confirmed ignored by Git |
| Frontend secret-setting scan | No Groq/HF secret-setting identifiers in source or production bundle |

Two upstream deprecation warnings remain in backend tests: Starlette's httpx TestClient compatibility and its AnyIO BlockingPortal alias. They do not affect passing tests and are not suppressed.

The oversized-response test initially generated a very large pytest case ID; explicit short IDs resolved the test-harness error. A short-sentence numeric-check regression and numeric CSV boolean import incompatibility were found, fixed, and covered by passing regression tests.

## Live provider limitations

- Groq credentials were present in an ignored backend `.env`; no key was printed or copied into tracked files. Structured generation with the configured default succeeded during a direct provider probe.
- The authenticated default HF embedding route returned valid `2 x 384` pooled vectors.
- At the time of this audit, the shared HF route rejected the text-pair payload. The subsequent integration pass added honest binary support through its zero-shot API; `HF_NLI_URL` is now optional and only selects true three-way NLI when configured.
- Wikipedia Action API, REST summary, REST search, and Wikidata endpoints all returned HTTP 403 during direct probes. The underlying network/provider policy was not determined. No alternate untrusted evidence source was substituted.
- Therefore live SUPPORTED/CONTRADICTED decisions are **not** demonstrated. Those paths are tested with explicit synthetic fixtures. The real environment demonstrated generation and honest degradation to REVIEW.

## Resource observations

The running backend after a live inspection measured approximately **65.2 MB Windows working set** and **48.3 MB private memory**. Defaulting OpenBLAS to one thread reduced unnecessary memory reservation for the small cosine operations. This is one local observation, not a concurrent load test, hosted-service benchmark, or a guarantee for other OS/library versions.

Final built JavaScript: main chunk about 232 KB and chart chunk about 370 KB before gzip (about 73 KB and 109 KB gzipped). CSS about 16 KB before gzip. These are build sizes, not network or render timing measurements.

Browser screenshots and temporary scripts/fixtures are under ignored `artifacts/` or the system temporary directory. Result screenshots use mocked provider data and are not evidence of a live factual verification. No classifier artifact, real labeled dataset, accuracy benchmark, deployment, or hosted endpoint was created.
