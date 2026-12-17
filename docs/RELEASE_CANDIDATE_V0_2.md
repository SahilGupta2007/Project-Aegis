# Project Aegis v0.2 release candidate

**Verifier update:** the current primary inspection uses local ONNX NLI, with lexical ranking after embedding failure. Hosted HF BART is an explicit legacy option. The saved validation results below describe the earlier release candidate. The promoted pipeline has not undergone formal re-evaluation. [Current architecture and setup](../README.md)

**Status:** prepared for owner review; nothing has been staged, committed, tagged, pushed, or deployed in this pass.

## README preview and visitor path

The root [README](../README.md) opens with the research-preview scope and a direct [saved demonstration screenshot](figures/research_preview_desktop.png). First-time visitors can run `cd frontend`, `npm ci`, `npm run dev`, then open `http://127.0.0.1:5173/?demo=structured`. The 13 records are historical, developer-assisted Wikidata responses. The production frontend build rendered them without a backend or API requests. The live dashboard now explains that hosted HF BART can leave the authoritative rule verdict at REVIEW, while free local NLI and Wikidata findings remain development-only experiments.

## Proposed release files

The release is the existing tracked repository plus the reviewed, nonignored worktree changes. The v0.2 delivery's exact 27-file change list is recorded in [research_preview_validation.json](research_preview_validation.json): README, frontend saved-demo and explanation UI, offline fixture tests, executed EDA notebook, annotation worksheet, screenshots, and delivery documentation. That file is a historical delivery snapshot; the landing-page guidance and this candidate document were added during release review.

Earlier uncommitted prerequisite work is also needed for the capabilities described in the README. It includes the Cloudflare adapter and configuration, optional local ONNX runtime and policy, development-only NLI and structured routes, experimental retrieval tools, corresponding frontend diagnostics, tests, and curated research reports. These are the existing files under `backend/app/`, `backend/benchmarks/`, `backend/scripts/`, `backend/tests/`, selected `backend/benchmark_results/`, `frontend/src/`, and `docs/`. Preserve them together; do not publish a README that describes features absent from the commit. Before this review, Git showed 21 modified tracked files and 106 untracked nonignored files; this document adds one untracked file.

The source-of-truth file list before staging is `git ls-files` plus `git ls-files --others --exclude-standard`. Review the exact proposed index with `git diff --cached --name-only` and `git diff --cached --check` **after** the owner authorizes staging. No index entries were created here.

Final polish brings the candidate to **231 nonignored files**, including the new [MIT license](../LICENSE) and [third-party notices](../THIRD_PARTY_NOTICES.md). It also updates the existing license notes and README links and styles controls in the two development panels.

Keep `backend/.env`, `frontend/.env`, `backend/.local_models/`, `backend/.benchmark_data/`, `frontend/node_modules/`, and `frontend/dist/` out of Git. The pinned local ONNX weights and large raw datasets remain ignored. The small internally trusted frozen Model A artifact and the curated saved demonstration JSON are intentionally included. The demonstration import is present in the production frontend bundle.

## Release description

Project Aegis v0.2 is a research preview of evidence-grounded LLM inspection. It presents live claim and evidence diagnostics, optional local ONNX and Wikidata experiments, an offline 13-case structured-data walkthrough, an executed 13-figure EDA notebook, and a blank independent evidence-review worksheet. Only deterministic rules control the production PASS/BLOCK/REVIEW decision. Live factual verification can remain REVIEW when evidence is unavailable or the hosted BART service returns HTTP 402. Local NLI has known false entailments; the frozen structured reliability benchmark remains 0/30 after Wikimedia maxlag. No production reliability or independent accuracy claim is made.

**Proposed commit message:** `release: prepare Project Aegis v0.2 research preview`

## Validation observed during release review

- Backend: 397 passed, 3 existing expected failures, 1 deprecation warning; Ruff check and format check passed; `pip check` passed.
- Frontend after the landing-guidance edit: 28 tests passed; lint and production build passed. Offline `npm ci --dry-run --offline --ignore-scripts` confirmed the lockfile resolves with the existing local cache; it was not a fresh installation.
- Production frontend preview: all 13 saved records rendered, with zero API requests, zero page errors, and no development-only live card.
- Notebook: all 16 code cells executed again to an ignored temporary output; all 13 PNGs decoded, with no cell errors. Saved charts and their written interpretations were inspected. Full public-clone re-execution still requires the documented ignored datasets and frozen raw signals.
- All 45 local Markdown links across 29 release Markdown files resolved, including the README links and screenshot assets.
- Current nonignored files and all three locally reachable Git commits were scanned for common Groq/HF/Cloudflare token patterns and personal machine paths. Current configured credential values were compared without printing them; none appeared in candidate files or scanned history. This limited scan cannot prove no other credential was ever exposed. Previously exposed keys were reported revoked by the owner; revocation was not independently tested.

## Release-readiness checklist

- [x] No change to frozen model weights, thresholds, benchmark labels, or production decision authority.
- [x] Saved demonstration works offline; live inspection does not silently fall back to fixtures.
- [x] Expected-failure tests and 0/30 structured benchmark are disclosed.
- [x] Real `.env` files, local ONNX weights, raw data, caches, and build artifacts are ignored.
- [x] README research statistics match saved summary artifacts for the checked protocols.
- [x] Re-ran frontend lint, tests, and build after the landing-guidance edit.
- [x] Production-build browser recheck: live guidance visible; all 13 saved records rendered; zero saved-mode API/external requests and page errors; development-only live card absent.
- [x] Added the MIT source license and updated the [license notes](../LICENSE_NOTES.md).
- [x] Documented upstream attribution and terms for curated evidence, benchmarks, models, and dependencies. FEVERFact raw data remains excluded.
- [x] Final polish passed frontend lint, all 28 frontend tests, and the production build. All 56 local Markdown links resolved. The eight edited files passed the local credential and machine path scan.
- [ ] If public-clone notebook re-execution is required, publish a lawful data/signal acquisition recipe or clearly retain the current view-only boundary. The existing notebook is executed and viewable without those files.
- [ ] After explicit approval, review the staged index for secrets and unintended files; then commit/push/tag separately as authorized.

No provider quota was used in this release review. The frozen Wikidata 30-case benchmark was not retried.
