# Post-training multiclass threshold tuning

## Decision

Keep **argmax as the default**. The tuned policy increased macro-F1 on its validation sample, but the separate evaluation improvement was small and uncertain, while accuracy and several class recalls decreased. This is a post-training decision rule; it is neither retraining nor probability calibration. TACO difficulty labels do not measure the probability that Llama solves a prompt, and `Cannot Solve` is the project name for TACO `VERY_HARD`.

## Method and data

The pretrained n6000 checkpoint, scaler, Jina and embeddings were not modified. The public TACO test parquet at revision `d593ed0a2becbbc952230bb89be09189bf1056dc` was read as the candidate pool. We normalized case and whitespace to group duplicate prompts, excluded groups with conflicting mapped labels, and randomly selected 60 unique problems per mapped class using seed 42. Each class was split into 30 validation and 30 evaluation problems. No normalized prompt identifier occurs in both splits. Three duplicate rows were collapsed and no conflicting normalized groups were found. Near-duplicates, alternate wordings and shared source problems can still cross partitions.

This is a **balanced, stratified diagnostic sample**, not an estimate of real-world prevalence. The original n6000 training data and split membership are unavailable: some TACO test problems may have been used to train the predictor. The evaluation partition is independent of threshold search, **not proven independent of model training**. Each sampled prompt was embedded and predicted once; `probabilities.json` records its normalized prompt SHA-256 ID, source row, ground truth, four softmax values, original class, partition, dataset and model/scaler hashes. The 16 examples from the earlier diagnostic were not treated as an independent test set.

The search tries 343 combinations with Easy fixed at 1 and each other threshold in {0.5, 0.67, 0.8, 1.0, 1.25, 1.5, 2.0}. For each class, `score = original_probability / threshold`; choose the highest score. Validation macro-F1 is primary; ties use balanced accuracy, minimum per-class recall, then closeness to equal thresholds with deterministic final ordering. All selection uses cached probabilities, not repeated Jina inference.

Selected thresholds: **Easy 1.0, Medium 0.5, Hard 1.25, Cannot Solve 1.5**. The configuration records the 120 validation prompt identifiers and checkpoint hash. The API fails with an error if the selected configuration does not match the checkpoint. Equal positive thresholds give the original argmax, including tie behavior.

## Before and after

Validation macro-F1: argmax 0.372; threshold 0.443. Final evaluation (120 items, 30/class):

| Metric | Argmax | Threshold |
|---|---:|---:|
| Accuracy | 0.400 | 0.392 |
| Macro-F1 | 0.381 | 0.386 |
| Weighted-F1 | 0.381 | 0.386 |
| Balanced accuracy | 0.400 | 0.392 |
| Quadratic weighted kappa | 0.323 | 0.323 |

Quadratic weighted kappa treats Easy, Medium, Hard and Cannot Solve as an ordinal progression. Because the evaluation classes were deliberately balanced, accuracy equals balanced accuracy and weighted-F1 equals macro-F1 here; these equalities need not hold in production.

Paired stratified bootstrap (2,000 replicates, seed 42, conditional on the chosen thresholds): evaluation macro-F1 change threshold minus argmax = +0.0049, 95% percentile interval [-0.0774, 0.0854]. This interval includes zero and does not account for uncertainty from model training, dataset selection or choosing thresholds on another split. These intervals do not establish independent generalization.

| Class | Precision argmax → threshold | Recall argmax → threshold | F1 argmax → threshold | Support |
|---|---:|---:|---:|---:|
| Easy | 0.500 → 0.538 | 0.433 → 0.233 | 0.464 → 0.326 | 30 |
| Medium | 0.500 → 0.322 | 0.100 → 0.633 | 0.167 → 0.427 | 30 |
| Hard | 0.281 → 0.296 | 0.533 → 0.267 | 0.368 → 0.281 | 30 |
| Cannot Solve | 0.516 → 0.619 | 0.533 → 0.433 | 0.525 → 0.510 | 30 |

![Evaluation per-class performance](per_class.svg)

Confusion matrices: rows are actual classes and columns are predicted classes, in the order Easy, Medium, Hard, Cannot Solve.

**Argmax**

| Actual / predicted | Easy | Medium | Hard | Cannot Solve |
|---|---:|---:|---:|---:|
| Easy | 13 | 2 | 10 | 5 |
| Medium | 3 | 3 | 20 | 4 |
| Hard | 7 | 1 | 16 | 6 |
| Cannot Solve | 3 | 0 | 11 | 16 |

Predicted distribution: Easy 26, Medium 6, Hard 57, Cannot Solve 31.

**Threshold**

| Actual / predicted | Easy | Medium | Hard | Cannot Solve |
|---|---:|---:|---:|---:|
| Easy | 7 | 15 | 5 | 3 |
| Medium | 1 | 19 | 9 | 1 |
| Hard | 4 | 14 | 8 | 4 |
| Cannot Solve | 1 | 11 | 5 | 13 |

Predicted distribution: Easy 13, Medium 59, Hard 27, Cannot Solve 21.

## Short prompts and deployment

A separate labeled short-prompt challenge could not be constructed defensibly: the 1,000-row TACO test file contains only three prompts of at most 35 words, with just EASY and MEDIUM source labels. The earlier hand-written short prompts lack validated TACO labels; they were not used in optimization or scored as a challenge set. More labeled short prompts are needed before claiming this policy fixes the reported symptom.

`PDP_DECISION_POLICY=argmax` is the default; use `threshold` to opt in. `confidence` is always the **original, uncalibrated softmax value of the selected class**, even if it is not the largest original value; `estimated_success_rate` remains null. The FastAPI response schema is unchanged. Port 8001 is preserved, no Ollama is required, and the live container was restored to argmax after testing.

Three prompts were sent to each live policy on port 8001; both returned neural responses and null success rate. For “Count Hamiltonian paths in a directed graph using bitmask dynamic programming.”, argmax returned Easy at 0.505087 and the threshold rule returned Medium at its original 0.405720 probability. The other two probes preserved their class. These unlabeled probes demonstrate integration only, not correctness. See `docker_argmax.json` and `docker_threshold.json`.

## Reproduce

From the repository root, with the application running and the model cached. Replace the container name if needed; downloading the pinned public parquet requires Internet (~246 MB). The inference step can take several minutes on CPU. Use new output filenames to preserve these results.

```bash
CONTAINER=prompt-difficulty-predictor-app-1
docker exec "$CONTAINER" python -c 'import requests; u="https://huggingface.co/datasets/BAAI/TACO/resolve/d593ed0a2becbbc952230bb89be09189bf1056dc/ALL/test-00000-of-00001.parquet"; r=requests.get(u,timeout=180); r.raise_for_status(); open("/tmp/pdp-taco-test.parquet","wb").write(r.content)'
docker exec -i "$CONTAINER" python - --parquet /tmp/pdp-taco-test.parquet < modeling/results/threshold_tuning/cache_probabilities.py > modeling/results/threshold_tuning/probabilities-new.json
docker cp modeling/results/threshold_tuning/probabilities-new.json "$CONTAINER":/tmp/pdp-probabilities-new.json
docker exec -i "$CONTAINER" python - --cache /tmp/pdp-probabilities-new.json < modeling/results/threshold_tuning/tune.py > modeling/results/threshold_tuning/comparison-new.json
python3 -m unittest tests.test_decision_policy -v
python3 modeling/results/threshold_tuning/docker_probe.py --policy argmax
PDP_DECISION_POLICY=threshold docker compose up -d
python3 modeling/results/threshold_tuning/docker_probe.py --policy threshold
PDP_DECISION_POLICY=argmax docker compose up -d
```

The artifact `comparison.json` includes every requested metric, both confusion matrices, distributions and bootstrap intervals. `render_chart.py` regenerates the chart from that file. Numerical values can differ slightly across hardware or dependency versions; existing requirements do not lock every dependency. Restore and verify original training provenance, group near-duplicates, collect labeled short inputs and evaluate on an independent, representative dataset before selecting a production default.
