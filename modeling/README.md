# Modeling and experiments

The deployed predictor uses `neural_network/network.py` and `predecir.py` with the n6000 artifacts under `neural_network/resultados_red/results/n6000/`. It predicts provisional TACO difficulty categories, not measured Llama success. See the [technical manual](../docs/technical/01_technical_manual.md) for architecture, training defaults and provenance limits.

`neural_network/preparar_datos_tacos.py` prepares labeled TACO prompts when appropriate source data is available; `network.py` contains embedding, feature and training code. The original labeled CSV and exact split are not present in this checkout. Do not overwrite existing models or historical embeddings when conducting new experiments. The earlier README referred to an `extract_prompts` module, an Ollama adapter, a notebook runner and sandbox files that are not present in this checkout; those commands are not supported here.

`src/data/` contains TACO access, auditing and candidate/export scripts. `src/evaluation/` and the shared `../inference/ollama_gateway.py` contain optional external Ollama generation components. The notebooks are experimental and require their own source data and dependencies; their presence does not verify an end-to-end execution or solution correctness.

Recorded data and model findings are retained in:

- [Neural diagnostic](results/diagnostics/report.md)
- [Threshold tuning methodology, cache and metrics](results/threshold_tuning/report.md)
- [Dataset audit](../docs/data/01_data_audit.md) and [traceability](../docs/data/02_prompt_traceability.md)
- Historical checkpoint folders and JSON/CSV reports in `results/` and `neural_network/resultados_red/`

For application use, start at the [root README](../README.md). No training or dataset regeneration is required to launch the application.
