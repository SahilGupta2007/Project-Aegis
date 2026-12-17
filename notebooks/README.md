# Project Aegis EDA

Run `Project_Aegis_EDA.ipynb` from the repository root or this directory. The notebook reads saved, local research artifacts only; it never calls a provider or loads a neural model.

```powershell
backend/.venv/Scripts/python -m venv notebooks/.venv
notebooks/.venv/Scripts/python -m pip install -r notebooks/requirements-eda.txt
notebooks/.venv/Scripts/python -m ipykernel install --prefix notebooks/.venv --name aegis-eda --display-name "Project Aegis EDA"
```

Open the notebook with the `Project Aegis EDA` kernel and run all cells. The separate local environment keeps EDA libraries out of backend production requirements; `notebooks/.venv/` is gitignored.

Execute it from start to finish without opening Jupyter (repository root):

```powershell
notebooks/.venv/Scripts/python -m nbconvert --to notebook --execute --inplace notebooks/Project_Aegis_EDA.ipynb --ExecutePreprocessor.kernel_name=aegis-eda --ExecutePreprocessor.timeout=180
```

Use the notebook environment's Python. On Windows with Anaconda on PATH, `-m jupyter nbconvert` can dispatch to a global executable. The end-term notebook includes the full frozen validation, five research sections and an architecture mapping. Its executed version has **26 code cells and 10 embedded PNG figures**. The local Windows validation used the selector event loop and encrypted loopback kernel transport for a warning-free run:

```powershell
notebooks/.venv/Scripts/python -c 'import asyncio; asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy()); from nbconvert.nbconvertapp import main; main()' --to notebook --execute --inplace notebooks/Project_Aegis_EDA.ipynb --ExecutePreprocessor.kernel_name=aegis-eda --ExecutePreprocessor.timeout=180 --KernelManager.transport_encryption=required
```

Required local files are listed and validated in the notebook. The downloaded datasets live in ignored `backend/.benchmark_data/`:

- SciFact: `data/claims_train.jsonl`, `claims_dev.jsonl`, and `corpus.jsonl`, from the [official release](https://github.com/allenai/scifact). The existing `benchmarks.scifact.download(Path("backend/.benchmark_data"))` helper obtains them.
- FEVER: `fever/shared_task_dev.jsonl` from the [official development release](https://fever.ai/download/fever/shared_task_dev.jsonl). The notebook reads the saved `fever_cross_domain/sample.json` and `predictions.jsonl`, so it does not need the 1.7 GB Wikipedia archive.
- FEVERFact: `claim_extraction_source/feverfact/test.jsonl` from the [research-author repository](https://github.com/aic-factcheck/claim_extraction) at commit `aa994ea19cad46698b3a3216e64eddc74e4c68a7`. Its inspected repository did not state a dataset license, so do not redistribute the raw source or audit rows.

The frozen SciFact, FEVER, and FEVERFact prediction JSONL files, and the assistant-audit CSV, must also be present under `backend/benchmark_results/`. These raw artifacts are gitignored; a public clone can *view the executed notebook* but cannot reproduce every cell without obtaining the same local data and saved signals. Re-running inference to recreate signals is outside EDA scope. Missing files raise explicit errors rather than producing synthetic replacements. See `docs/EVALUATION.md` for the frozen protocols and sources.

The FEVER Wikipedia archive is **not** loaded: the notebook uses the saved selected gold-evidence references and evidence passages. No raw dataset, credential, model weight, or cache is included in the notebook.

Chart interpretations are descriptive, with explicit axes and label mappings. The original FEVER dev release (6,666 per class) and the selected 100-per-class subset are displayed separately. Missing gold evidence for FEVER NEI and SciFact NOINFO is intentional. The SciFact section uses SciPy, installed with scikit-learn, for the rank tests. The notebook validates both SciFact SHA-256 hashes, frozen feature order, extraction sample IDs and identical gold annotations across the three 200-case runs. It retains every record, including duplicates and outliers. FEVERFact outputs contain aggregate statistics only.
