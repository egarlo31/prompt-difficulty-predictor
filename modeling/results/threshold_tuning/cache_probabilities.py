"""Sample TACO deterministically and run the existing neural predictor once per prompt."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from modeling.neural_network.predecir import CLASES, cargar_jina, cargar_modelo, predecir
from backend.api.neural import MODEL_DIR

LABELS = {'EASY': 'Easy', 'MEDIUM': 'Medium', 'HARD': 'Hard',
          'MEDIUM_HARD': 'Hard', 'VERY_HARD': 'Cannot Solve'}
REVISION = 'd593ed0a2becbbc952230bb89be09189bf1056dc'

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--parquet', required=True)
    p.add_argument('--per-class', type=int, default=60)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--batch-size', type=int, default=8)
    args = p.parse_args()
    data = pq.read_table(args.parquet, columns=['question', 'difficulty']).to_pylist()
    groups = defaultdict(list)
    for row_id, row in enumerate(data):
        prompt = row['question']
        label = LABELS.get(str(row['difficulty']).strip().upper())
        if not isinstance(prompt, str) or not prompt.strip() or label is None:
            continue
        prompt = prompt.strip()
        key = re.sub(r'\s+', ' ', prompt).casefold()
        groups[key].append((row_id, prompt, label, row['difficulty']))
    # Exclude conflicting labels and collapse normalized duplicates BEFORE splitting.
    candidates = defaultdict(list)
    conflicts = 0
    for key, rows in groups.items():
        if len({r[2] for r in rows}) > 1:
            conflicts += 1
            continue
        row_id, prompt, label, raw = rows[0]
        candidates[label].append({'id': hashlib.sha256(key.encode()).hexdigest(),
                                  'row': row_id, 'prompt': prompt, 'label': label,
                                  'raw_label': raw, 'words': len(prompt.split())})
    rng = np.random.default_rng(args.seed)
    records = []
    for label in CLASES:
        pool = candidates[label]
        if len(pool) < args.per_class:
            raise ValueError(f'Not enough distinct prompts for {label}: {len(pool)}')
        for i, index in enumerate(rng.permutation(len(pool))[:args.per_class]):
            record = pool[int(index)].copy()
            record['partition'] = 'validation' if i < args.per_class // 2 else 'evaluation'
            records.append(record)
    model, scaler = cargar_modelo(MODEL_DIR)
    jina = cargar_jina()
    for start in range(0, len(records), args.batch_size):
        batch = records[start:start + args.batch_size]
        probabilities = predecir([r['prompt'] for r in batch], model, scaler, jina)
        for row, prob in zip(batch, probabilities):
            row['probabilities'] = [float(x) for x in prob]
            row['original_prediction'] = CLASES[int(np.argmax(prob))]
            # Original full text is available by parquet row ID; do not duplicate the dataset.
            del row['prompt']
        print(f'inferred {min(start + args.batch_size, len(records))}/{len(records)}', file=sys.stderr, flush=True)
    output = {'dataset': 'BAAI/TACO', 'revision': REVISION, 'source_split': 'test',
              'dataset_sha256': digest(args.parquet), 'seed': args.seed,
              'selection': f'{args.per_class} normalized unique prompts per mapped class; half validation, half evaluation',
              'independence_from_model_training': 'unknown',
              'classes': CLASES, 'checkpoint_sha256': digest(MODEL_DIR / 'modelo.pt'),
              'scaler_sha256': digest(MODEL_DIR / 'scaler.joblib'),
              'excluded_conflicting_normalized_groups': conflicts,
              'normalized_duplicate_rows_collapsed': sum(len(g)-1 for g in groups.values()),
              'available_unique_per_class': dict(Counter({k:len(v) for k,v in candidates.items()})),
              'records': records}
    json.dump(output, sys.stdout, ensure_ascii=False, indent=2, allow_nan=False)
    print()

if __name__ == '__main__':
    main()
