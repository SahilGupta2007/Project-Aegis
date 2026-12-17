# Third-party notices

The [MIT license](LICENSE) covers Aegis project code. Third-party content and dependencies retain their upstream terms.

## Evidence and benchmarks

- **Wikidata structured statements** in the saved demonstration are contributed by Wikidata contributors and released under the [CC0 1.0 Public Domain Dedication](https://creativecommons.org/publicdomain/zero/1.0/). The demonstration retains entity and statement links. Documents or pages cited by statements retain their own terms. [Wikidata licensing](https://www.wikidata.org/wiki/Wikidata:Licensing)
- **Wikipedia text excerpts** in saved evidence and research reports are attributed to Wikipedia contributors under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), subject to article-specific notices. The evidence records carry source article links where available. Excerpts may be shortened. For the historical FEVER Wikipedia archive, consult the dataset's release terms, including its CC BY-SA 3.0 fallback. [Wikimedia licensing terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content)
- **SciFact** was created by David Wadden, Shanchuan Lin, Kyle Lo, Lucy Lu Wang, Madeleine van Zuylen, Arman Cohan, and Hannaneh Hajishirzi. Its annotations and evidence labels are CC BY 4.0, and abstracts are ODC-BY 1.0. Raw dataset files are excluded from this repository and ignored under `backend/.benchmark_data/`. [SciFact repository and license](https://github.com/allenai/scifact)
- **FEVER** was created by James Thorne, Andreas Vlachos, Christos Christodoulopoulos, and Arpit Mittal. Raw FEVER datasets and the Wikipedia archive are excluded from this repository and ignored under `backend/.benchmark_data/`. [FEVER dataset, citation, and license](https://fever.ai/dataset/fever.html)
- **FEVERFact** is credited to the authors of the upstream claim extraction research. The frozen project metadata did not identify a dataset license. Raw source examples and audit rows are excluded. [FEVERFact source repository](https://github.com/aic-factcheck/claim_extraction)

## Models and libraries

- The local NLI experiment uses the Apache-2.0 [NLI DeBERTa v3 xsmall model](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/tree/a150876415327c80daeff35ca6f68f5ed8cf5c24) at the revision recorded in the [download manifest](backend/app/local_nli_manifest.json). ONNX weights are downloaded separately and ignored.
- The project references [BAAI BGE small English v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5), [Facebook BART Large MNLI](https://huggingface.co/facebook/bart-large-mnli), and Groq-hosted [OpenAI gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b). Refer to the model cards for upstream notices and to the providers for hosted-service terms.
- The small bundled Model A artifact is an Aegis logistic regression classifier trained using SciFact numerical features. Its training and evaluation are described in the [frozen verifier report](backend/benchmark_results/scifact_final_verifier/final_report.md).
- The frontend uses React, Vite, TypeScript, Tailwind CSS, Lucide, and Recharts. The backend uses FastAPI, Uvicorn, Pydantic Settings, HTTPX, and NumPy. Optional work uses scikit-learn, ONNX Runtime, Hugging Face Tokenizers, and the notebook analysis stack. See the [frontend lockfile](frontend/package-lock.json), [backend requirements](backend/requirements.txt), and [notebook requirements](notebooks/requirements-eda.txt) for package details. Consult the packages' own license and notice files when redistributing them.
