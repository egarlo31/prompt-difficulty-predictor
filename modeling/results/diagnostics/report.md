# Neural predictor diagnostic audit

Date: 2026-12-11. This audit does not train or change model, embeddings, original data, or historical results. The task is TACO problem difficulty classification. “Cannot Solve” is this project's name for TACO VERY_HARD; it is **not evidence that Llama cannot solve the problem**, and the output probabilities are not Llama success rates.

## Main findings

- Short-input behavior is reproduced: 7/8 hand-written short prompts were predicted Easy, one Medium. These are chosen probes without ground-truth labels, not a representative frontend sample. In contrast, 16 complete TACO problems yielded Easy 5, Medium 1, Hard 3, Cannot Solve 7. This is not global evidence of a single-class collapse.
- The 16 TACO rows are four selected per mapped class from the beginning of the published test file, not a random or representative sample. They are **not verified independent**: training membership and exact split are missing, and the preparation code recursively ingests any compatible file in its input folder, including test. Therefore the sample metrics below are descriptive only, not a valid held-out estimate. The individual complete prompts, URLs, indices, features, full precision probabilities and API outputs are in `evaluation.json`.
- Direct Python and the live Docker API agreed on class and predictor for all 24 inputs. Maximum absolute difference in returned winning probability was 5.37e-7. The API exposes only the winning probability, so the entire API softmax vector cannot be compared without changing its contract. Direct inference used a batch; the API inferred each trimmed input separately.
- The fitted scaler's log-word-count mean is 5.53877 (inverse transform exp(mean)-1 ≈ 253 words; a geometric-scale reference, not arithmetic average) and standard deviation 0.59681. The short probes (8–11 words) are 5.12–5.60 standard deviations below this mean; their median length is 10.5 words versus 311.5 for the selected TACO prompts. This confirms a large feature-distribution shift, but does not establish that length alone caused the predictions: other features and embeddings also differ. The softmax values are not demonstrated calibrated probabilities.

## Data and provenance

The original `labeled_prompts.csv`, source data and recorded split indices were not found in this checkout. `emb_6000.npy` has shape (6000, 768), float32, SHA-256 `34418ada361072cdd20986fe19b9244c0f7bb7687c5e627efc3c67b4857ca32a`. The scaler reports `n_samples_seen_=4200`, consistent with (but not proof of) the code's 70% split on 6000 records. The actual training class distribution cannot be recovered. Existing `integrity_report.json` reports raw TACO train counts EASY 8904, MEDIUM 3244, MEDIUM_HARD 2745, HARD 3162, VERY_HARD 2374 and UNKNOWN 5014; those are **not** the n6000 training distribution. The same historical report says 1000 test records, 200 per raw difficulty; the downloaded test parquet confirms that distribution. After merging HARD and MEDIUM_HARD the test is 200/200/400/200.

The sampled data came from [BAAI/TACO](https://huggingface.co/datasets/BAAI/TACO), pinned revision `d593ed0a2becbbc952230bb89be09189bf1056dc`, `ALL/test-00000-of-00001.parquet`. Its SHA-256 is recorded in `evaluation.json`. Rows are first four nonempty in file order per mapped class; Hard includes two HARD and two MEDIUM_HARD. Duplicate audit of the 1000 test questions found three additional exact duplicates (also three after lowercase/whitespace normalization); it cannot determine overlap with the unavailable n6000 training rows. The historical report's zero train/test URL overlap is not a prompt-duplicate or training-membership check.

Preparation maps EASY→Easy, MEDIUM→Medium, MEDIUM_HARD and HARD→Hard, VERY_HARD→Cannot Solve, drops unknowns and exact duplicate prompt strings before sampling. Training and inference use the checkpoint class order Easy, Medium, Hard, Cannot Solve. Mapping is consistent in the inspected code and checkpoint, but the actual input CSV's labels cannot be verified. Deduplication is exact only, prior to random splitting; whitespace variants, near duplicates, repeated problems and multiple sources remain possible leakage. Identical prompts with conflicting labels would retain the first before labels are mapped. Preparation does not preserve a provenance or split manifest.

The training path checks only matching row count between CSV and embedding array (`network.py` around lines 301–310). No prompt IDs or hashes bind embedding rows to source rows. Matching shape cannot establish alignment, and mismatch would silently associate vectors with wrong prompts. Neither the exact CSV nor generation manifest is available, so alignment cannot be verified or declared broken.

## Encoder, features and checkpoint

`network.py` calls Jina `from_pretrained` without a revision when generating embeddings; `predecir.py` pins model revision `516f4baf13dec4ddddda8631e019b5737c8bc250` and code revision `3baf9e3ac750e76e8edd3019170176884695fb94`. The training revision and exact encoder code/tokenizer are not recorded, so equivalence is unverified; a version mismatch is a plausible hypothesis, not a proven cause. Both current call sites use `encode(..., batch_size=16, max_length=1024)` and evaluation mode. Inspected cached inference code defaults to tokenizer padding and truncation and mean pooling; it obtains the tokenizer via `AutoTokenizer.from_pretrained(config._name_or_path)` without an explicit revision. The historical encoder's tokenizer, pooling and truncation cannot be established from the array alone. Prompt lengths exceeding 1024 tokens may be truncated; no historical truncation statistics exist.

The current feature extractor uses the same order and `scaler.transform` at inference as in the inspected training code; `caracteristicas.json` matches the ten hard-coded feature names in order. The fitted scaler has 10 inputs; it loads successfully. This is evidence of compatibility with current code, not proof that the saved scaler was fitted on the intended embeddings and labels. With the code as written, the scaler is fit only to training indices. The architecture is reconstructed from checkpoint configuration `dim_emb=768`, `dim_num=10`; strict `load_state_dict` succeeded on CPU, and checkpoint classes match the code. Artifact SHA-256 values are in `evaluation.json`.

## Training history and interpretation

`historial.csv` records best validation macro-F1 0.4861258041 at epoch 2; training loss drops from 1.2014 to 0.5800 by epoch 10 while validation macro-F1 never exceeds the epoch-2 score. The code keeps the best validation state and stops after eight non-improving epochs; this pattern is consistent with overfitting after epoch 2, but training F1/loss on validation and generalization to an independent set are unavailable. It is not enough to establish whether the early model also underfits. The saved checkpoint has no epoch, dataset hash, split IDs or training log linking its weights to epoch 2; current code would save the best state, but historical execution cannot be independently verified.

## Descriptive metrics for 16 selected TACO rows

Only four examples per class, deliberately balanced and potentially seen in training: do not generalize these scores. Accuracy 0.500 and macro-F1 0.4745.

| Label | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Easy | 0.600 | 0.750 | 0.667 | 4 |
| Medium | 1.000 | 0.250 | 0.400 | 4 |
| Hard | 0.333 | 0.250 | 0.286 | 4 |
| Cannot Solve | 0.429 | 0.750 | 0.545 | 4 |

Confusion matrix: rows are source labels; columns are predicted classes.

| Actual \ Predicted | Easy | Medium | Hard | Cannot Solve |
|---|---:|---:|---:|---:|
| Easy | 3 | 0 | 0 | 1 |
| Medium | 1 | 1 | 1 | 1 |
| Hard | 1 | 0 | 1 | 2 |
| Cannot Solve | 0 | 0 | 1 | 3 |

## Full softmax outputs

Rows `Tn` use zero-based test parquet row n; `Sn` are the short prompts listed immediately below. The full prompt text for all TACO rows is in `evaluation.json`. Values below are rounded to six decimal places; consult JSON for full precision.

| Input | True label | Predicted | Easy | Medium | Hard | Cannot Solve |
|---|---|---|---:|---:|---:|---:|
| T0 | Medium | Hard | 0.339873 | 0.288178 | 0.348403 | 0.023547 |
| T1 | Cannot Solve | Hard | 0.077820 | 0.198218 | 0.514969 | 0.208992 |
| T2 | Hard | Cannot Solve | 0.099317 | 0.100304 | 0.322752 | 0.477627 |
| T3 | Hard | Cannot Solve | 0.050249 | 0.090957 | 0.239162 | 0.619632 |
| T4 | Hard | Easy | 0.707967 | 0.123536 | 0.135258 | 0.033239 |
| T5 | Easy | Cannot Solve | 0.236694 | 0.172532 | 0.280972 | 0.309802 |
| T6 | Medium | Medium | 0.284001 | 0.332638 | 0.298511 | 0.084850 |
| T7 | Medium | Easy | 0.384455 | 0.241047 | 0.338794 | 0.035704 |
| T8 | Hard | Hard | 0.234092 | 0.151862 | 0.333949 | 0.280098 |
| T10 | Cannot Solve | Cannot Solve | 0.058577 | 0.078407 | 0.301583 | 0.561434 |
| T11 | Easy | Easy | 0.699736 | 0.214712 | 0.076889 | 0.008663 |
| T12 | Medium | Cannot Solve | 0.071893 | 0.133112 | 0.261863 | 0.533132 |
| T18 | Cannot Solve | Cannot Solve | 0.104499 | 0.102164 | 0.337439 | 0.455898 |
| T19 | Easy | Easy | 0.994339 | 0.004038 | 0.001623 | 0.000000 |
| T24 | Easy | Easy | 0.871483 | 0.103263 | 0.025182 | 0.000071 |
| T36 | Cannot Solve | Cannot Solve | 0.020789 | 0.042036 | 0.206454 | 0.730722 |
| S0 | unlabeled | Easy | 0.998551 | 0.001064 | 0.000384 | 0.000000 |
| S1 | unlabeled | Easy | 0.972301 | 0.018050 | 0.009647 | 0.000002 |
| S2 | unlabeled | Medium | 0.408292 | 0.503902 | 0.087726 | 0.000080 |
| S3 | unlabeled | Easy | 0.561267 | 0.234443 | 0.203286 | 0.001005 |
| S4 | unlabeled | Easy | 0.505086 | 0.405721 | 0.088711 | 0.000482 |
| S5 | unlabeled | Easy | 0.944522 | 0.042968 | 0.012497 | 0.000012 |
| S6 | unlabeled | Easy | 0.429081 | 0.377302 | 0.191307 | 0.002311 |
| S7 | unlabeled | Easy | 0.977977 | 0.020382 | 0.001641 | 0.000000 |

Short probes:

- S0: Write a function that returns the sum of two integers.
- S1: Given an array, find two numbers whose sum equals a target.
- S2: Find the shortest path in a weighted graph using Dijkstra algorithm.
- S3: Implement a lazy propagation segment tree for range updates and queries.
- S4: Count Hamiltonian paths in a directed graph using bitmask dynamic programming.
- S5: Prove correctness of an asynchronous Byzantine consensus algorithm.
- S6: Implement a concurrent lock-free hash table with safe memory reclamation.
- S7: Escribe una función que ordene una lista de números.

## Recommended next actions

1. Recover the actual training CSV in original order, source file hashes, exact split IDs, embedding generation environment and Jina/tokenizer revisions. Verify every embedding row with stored prompt hashes; recompute a small matching sample only in a new diagnostic location if authorized. Do not overwrite the original artifacts.
2. Establish a genuinely independent, provenance-tracked evaluation set, grouped by normalized/near-duplicate problem and source, and keep it separate from training and model selection. Report class counts, per-class precision/recall/F1 and confusion matrix on that set; include both full statements and realistic short user inputs with independently established labels.
3. Perform controlled paired experiments on the same problem (full statement versus carefully defined shorter versions), inspect token lengths/truncation and standardized feature values, and test inference against the exact training encoder revision. This can distinguish length/feature shift from semantic and revision effects; the present sample cannot.
4. Review presentation and intended use: TACO labels describe benchmark difficulty, not the probability that a particular LLM succeeds. Model-specific estimates would need separately collected outcomes with a specified model/version, prompt, decoding, tests and evaluation protocol; calibrate and validate on independent data before presenting success rates.
5. Only after data provenance and evaluation are fixed, decide whether retraining or other model changes are warranted; compare to simple baselines and inspect class-wise errors. No training is performed in this audit.

## Reproduce

Requires a running neural application with the same checkpoint and cache, and Docker access. The command fetches the pinned 246 MB public test parquet into the container's temporary directory and runs the diagnostic with the repository script on stdin. It does not modify historical results. Use a **new** output filename to preserve this audit. Confirm the container name before running.

```bash
CONTAINER=prompt-difficulty-predictor-app-1
docker exec "$CONTAINER" python -c 'import requests; u="https://huggingface.co/datasets/BAAI/TACO/resolve/d593ed0a2becbbc952230bb89be09189bf1056dc/ALL/test-00000-of-00001.parquet"; r=requests.get(u,timeout=180); r.raise_for_status(); open("/tmp/pdp-taco-test.parquet","wb").write(r.content)'
docker exec -i "$CONTAINER" python - --parquet /tmp/pdp-taco-test.parquet < modeling/results/diagnostics/diagnose.py > modeling/results/diagnostics/evaluation-new.json
```

The default API URL is `http://127.0.0.1:8000/api/v1/predict` inside the container. The script records API errors per prompt, and saves the full four-way distribution from direct inference, all prompts, labels, model hashes and descriptive metrics. Dependencies are supplied by the existing application image. Small floating-point differences across runtimes are possible. The 1000-row duplicate check can be reproduced with `pyarrow.parquet.read_table(path, columns=['question'])`, then pandas `duplicated()` on both raw questions and `str.strip().str.lower().str.replace(r'\s+', ' ', regex=True)`.
