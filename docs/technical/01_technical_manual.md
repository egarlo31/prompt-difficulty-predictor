# Technical manual

## Architecture and boundaries

The browser loads `frontend/index.html`, CSS and JavaScript from FastAPI. `backend/main.py` mounts static files after API routes. `backend/api/endpoints.py` routes requests; `backend/api/neural.py` lazily caches the checkpoint, scaler and encoder, serializes inference with a lock, and maps the result into the existing response schema. Compose selects `PDP_PREDICTOR=neural`; the backend retains a separate heuristic mode for local experiments. The frontend sends a request and displays an error if it fails; it does not implement an inference fallback.

For diagrams of the deployed application and launcher lifecycle, see [architecture overview](../architecture/01_architecture_overview.md). Separate modeling and external Ollama generation modules are experimental and are not needed for deployed inference. There is no database, sandbox execution, or automatic LLM download.

## Neural inference

`modeling/neural_network/predecir.py` loads `modelo.pt` and `scaler.joblib` from `modeling/neural_network/resultados_red/results/n6000/` by default. The checkpoint holds a state dictionary, class order and configuration (`dim_emb=768`, `dim_num=10`). It instantiates `RedDificultad` from `network.py` and uses strict state-dictionary loading. The Jina `jinaai/jina-embeddings-v2-base-code` encoder is frozen in evaluation mode, with pinned model revision `516f4baf13dec4ddddda8631e019b5737c8bc250` and code revision `3baf9e3ac750e76e8edd3019170176884695fb94`. Inference uses `encode(batch_size=16, max_length=1024)` and the saved scaler. The inspected Jina code uses tokenizer padding/truncation and mean pooling; its historical training revision and tokenizer cannot be verified from the saved embedding array.

The numerical branch uses ten ordered features: log characters, log words, log lines, example count, constraint count, log number count, log10 maximum number, symbol proportion, modulo mention and query mention. `StandardScaler.transform` applies fitted means/scales. The embedding goes through LayerNorm; numeric inputs pass `Linear(10,64) → ReLU → Dropout(0.3) → Linear(64,64) → ReLU`. Concatenated 768+64 features pass `Linear(832,256) → ReLU → Dropout(0.3) → Linear(256,4)`. The model outputs logits; inference applies softmax and the selected policy. Dropout is inactive in evaluation mode.

`PDP_DECISION_POLICY=argmax` selects the maximum original probability. `threshold` selects `argmax(probability[i]/threshold[i])`; it does not renormalize or calibrate probabilities. `backend/api/decision_policy.py` checks positive finite thresholds, class names and checkpoint SHA-256. Confidence in the response is the original softmax of the chosen class; `estimated_success_rate` is null. Labels are Easy, Medium, Hard and Cannot Solve; the last maps to TACO VERY_HARD, not LLM inability.

## Implemented training workflow and provenance

`preparar_datos_tacos.py` recursively reads eligible TACO files, drops duplicate prompt strings, maps EASY→Easy, MEDIUM→Medium, MEDIUM_HARD/HARD→Hard and VERY_HARD→Cannot Solve, drops unknown labels, and can sample with seed 42. `network.py` computes Jina embeddings, features and a stratified 70/15/15 train/validation/test split with seed 42; the scaler is fit on training only. Training uses inverse-frequency class weights, cross-entropy, AdamW (learning rate 0.001, weight decay 0.0001), batch size 64, up to 60 epochs and early stopping after eight validation macro-F1 non-improvements. It restores the best validation weights, reports class metrics/confusion matrix on test, and writes checkpoint, scaler, feature names and history. These are code defaults, not independent proof of every parameter used historically.

The existing n6000 history reports best validation macro-F1 0.4861 at epoch 2. The original CSV, row IDs, splits and exact training Jina revision are unavailable. The array contains 6000×768 vectors, but row alignment cannot be verified from shape alone. The saved scaler saw 4200 samples. Current training checks only row count, not prompt-to-vector hashes. See [diagnostic report](../../modeling/results/diagnostics/report.md); do not treat historical model test numbers as independently reproduced.

## Threshold optimization

The recorded deterministic search anchored Easy at 1.0 and searched the other three thresholds over `[0.5, 0.67, 0.8, 1, 1.25, 1.5, 2]` for validation macro-F1; balanced accuracy and minimum class recall break ties. The selected thresholds are Easy 1, Medium 0.5, Hard 1.25 and Cannot Solve 1.5. Each of 240 normalized-unique TACO test-file rows was inferred once and cached, with a balanced 120/120 validation/evaluation split. This is separate from threshold selection but not proven independent of original training.

| Metric, 120 evaluation rows | Argmax | Threshold |
|---|---:|---:|
| Macro-F1 | 0.3808 | 0.3858 |
| Accuracy / balanced accuracy | 0.4000 | 0.3917 |
| Quadratic weighted kappa | 0.3231 | 0.3226 |

Paired stratified bootstrap 95% interval for macro-F1 change: approximately −0.0774 to +0.0854. Medium recall improved while Easy and Hard recall declined; the inconclusive result supports retaining argmax as default. Full metrics, confusion matrices, per-class chart, hashes and reproducible scripts are in the [threshold report](../../modeling/results/threshold_tuning/report.md).

## API

- `GET /api/v1/health`: returns HTTP availability, not model readiness.
- `GET /api/v1/ready`: requires neural mode and runs a sample neural inference; failure returns 503 and logs the cause.
- `POST /api/v1/predict`: accepts JSON `{ "prompt": "...", "model_target": "..." }`; `model_target` is optional. Empty prompts are rejected. Neural inference failures return 503 rather than heuristic fallback.
- `GET /docs`: FastAPI OpenAPI interface.

A real Docker response recorded in [docker_argmax.json](../../modeling/results/threshold_tuning/docker_argmax.json) for `{"prompt":"Write a function that returns the sum of two integers."}` included:

```json
{"predictor":"neural","difficulty":"Easy","confidence":0.9985509514808655,"estimated_success_rate":null,"model_target":"TACO","details":{"description":"La red estima la dificultad según las etiquetas de TACO. Cannot Solve corresponde a la categoría Very Hard de TACO. La confianza es la probabilidad original de la clase elegida, sin calibrar; no mide la probabilidad de éxito de Llama.","word_count":10,"line_count":1,"features_detected":[]}}
```

Actual predictions vary with prompt, checkpoint, encoder and numerical runtime. Health returns `{"status":"ok","service":"prompt-difficulty-predictor","version":"0.1.0"}`; readiness returns `{"status":"ready","predictor":"neural"}` after successful inference. API version 0.1.0 is not an established repository release version.

## Deployment and configuration

`Dockerfile` uses official `python:3.12-slim`, CPU PyTorch 2.6.0, non-root UID 10001 and Uvicorn on internal port 8000. It copies the API, frontend, inference modules and required n6000 artifacts. `compose.yaml` publishes `127.0.0.1:${PDP_PORT:-8001}:8000`, sets neural mode and mounts `huggingface_cache` at `HF_HOME=/app/.cache/huggingface`. First model load may download files; the named volume survives ordinary stop/down. No token is baked into the image. `OLLAMA_HOST` is optional, with `host.docker.internal` and a host-gateway mapping; the predictor does not use it.

`PDP_REPO_DIR`, `PDP_REPO_URL`, `PDP_PORT`, `PDP_READY_TIMEOUT`, `PDP_COMPOSE_PROJECT`, `PDP_DECISION_POLICY` and installer `PDP_BIN_DIR` configure launcher operation. The neural module also supports `PDP_MODEL_DIR` and `PDP_THRESHOLDS_PATH` when explicitly supplied to the application environment. The launcher starts Compose, checks HTTP health, then waits up to the configured bound for real inference. `predictor stop` retains the container and cache; standard uninstall removes containers but retains repository, image and cache. Purge requires explicit confirmation and ownership/data checks.

## CLI and maintenance

`install.sh` selects an existing writable PATH directory when possible, supports an explicit directory, refuses unrelated executables, and uses `sudo` only for a protected destination. It adds an installed-command marker; it does not edit shell configuration. `bin/predictor` clones into a separate managed checkout and writes an ownership marker for new clones, fetches and fast-forwards without reset, uses a project-specific Compose name, builds when the image revision label differs, checks readiness and opens a browser when available. Uninstall refuses unmarked checkouts; purge additionally checks for local/ignored files, shared project volumes, and containers using the image. Existing old clones without a marker require manual review. Do not set `PDP_REPO_DIR` to a development checkout.

When `PDP_REPO_DIR` is absent, both uninstall modes verify the installed-command
marker and remove only that executable without invoking Docker or Git. Purge
still requires `yes`. Docker resources are not inspected or removed: an absent
checkout does not prove that no resources remain from an earlier installation.
An existing directory or dangling symlink is not treated as an absent checkout;
the normal Docker and ownership safeguards still apply.

To maintain the model, validate a replacement checkpoint, matching architecture, scaler, feature order, class order and encoder on an independently held-out dataset; provide them through a compatible deployment change. Threshold configuration is tied to the original checkpoint hash and must be re-evaluated for a new checkpoint. Preserve the old artifacts and provenance. Update dependencies with a fresh build and compatibility tests, especially pinned Transformers; not all requirements are fully locked. Frontend files are under `frontend/`; API routing and schemas are in `backend/api/`. New routes should preserve existing contracts. Add shell commands to `bin/predictor` and document their resource ownership and failure behavior.

```bash
python3 -m unittest tests.test_decision_policy tests.test_uninstall_safety -v
# Readiness tests need the backend dependencies; for a running compatible container:
docker exec -i CONTAINER_NAME python - < tests/test_readiness.py
docker compose build --no-cache
docker compose up
```

See the [user manual](../user/01_user_manual.md) for installation, lifecycle and troubleshooting, and [release validation](validation_report.md) for tested boundaries.
