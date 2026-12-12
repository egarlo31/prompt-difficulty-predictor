"""Read-only n6000 audit. See report.md for invocation and provenance limits."""
import argparse, hashlib, json, os, sys, urllib.request
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import torch
from sklearn.metrics import classification_report, confusion_matrix
from modeling.neural_network.network import CLASES, NOMBRES_CARACTERISTICAS, extraer_caracteristicas
from modeling.neural_network.predecir import cargar_modelo, cargar_jina, predecir
from backend.api.neural import MODEL_DIR

MAP = {'EASY':'Easy', 'MEDIUM':'Medium', 'MEDIUM_HARD':'Hard', 'HARD':'Hard', 'VERY_HARD':'Cannot Solve'}
SHORT = [
    'Write a function that returns the sum of two integers.',
    'Given an array, find two numbers whose sum equals a target.',
    'Find the shortest path in a weighted graph using Dijkstra algorithm.',
    'Implement a lazy propagation segment tree for range updates and queries.',
    'Count Hamiltonian paths in a directed graph using bitmask dynamic programming.',
    'Prove correctness of an asynchronous Byzantine consensus algorithm.',
    'Implement a concurrent lock-free hash table with safe memory reclamation.',
    'Escribe una función que ordene una lista de números.',
]

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--parquet', required=True, help='TACO test parquet at the revision in report.md')
    p.add_argument('--api', default='http://127.0.0.1:8000/api/v1/predict')
    p.add_argument('--per-class', type=int, default=4)
    a=p.parse_args()
    data=pq.read_table(a.parquet, columns=['question','difficulty','url']).to_pandas()
    records=[]; counts=Counter()
    for idx,row in data.iterrows():
        label=MAP.get(str(row['difficulty']).strip().upper())
        if label and counts[label] < a.per_class and isinstance(row['question'],str) and row['question'].strip():
            records.append({'group':'taco_test_sample','row':int(idx),'source_difficulty':row['difficulty'], 'label':label,'url':None if pd.isna(row['url']) else row['url'],'prompt':row['question'].strip()})
            counts[label]+=1
    if any(counts[c] < a.per_class for c in CLASES): raise RuntimeError(f'Insufficient sample: {counts}')
    records += [{'group':'short_unlabeled','row':i,'label':None,'prompt':x} for i,x in enumerate(SHORT)]
    model,scaler=cargar_modelo(MODEL_DIR); jina=cargar_jina()
    prompts=[r['prompt'] for r in records]
    probs=predecir(prompts,model,scaler,jina)
    nums=extraer_caracteristicas(prompts)
    for i,r in enumerate(records):
        scores=probs[i]; r['probabilities']={c:float(scores[j]) for j,c in enumerate(CLASES)}
        r['predicted']=CLASES[int(scores.argmax())]
        r['words']=len(r['prompt'].split()); r['characters']=len(r['prompt'])
        r['numeric_features']=dict(zip(NOMBRES_CARACTERISTICAS,map(float,nums[i])))
        req=urllib.request.Request(a.api,data=json.dumps({'prompt':r['prompt']}).encode(),headers={'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(req,timeout=180) as response: api=json.load(response)
            r['api']={'predictor':api['predictor'],'difficulty':api['difficulty'],'confidence':api['confidence']}
            r['api_matches_direct']=(api['predictor']=='neural' and api['difficulty']==r['predicted'] and abs(api['confidence']-float(scores.max()))<1e-5)
        except Exception as exc: r['api_error']=str(exc)
    labeled=[r for r in records if r['label']]
    true=[r['label'] for r in labeled]; pred=[r['predicted'] for r in labeled]
    ckpt=torch.load(MODEL_DIR/'modelo.pt',map_location='cpu')
    out={'provenance':{'dataset':'BAAI/TACO','revision':'d593ed0a2becbbc952230bb89be09189bf1056dc','split':'test','parquet_sha256':sha(a.parquet),'selection':'first 4 non-empty rows per mapped class in file order' if a.per_class==4 else f'first {a.per_class} non-empty rows per mapped class in file order','independence':'unknown; training rows unavailable', 'checkpoint_sha256':sha(MODEL_DIR/'modelo.pt'),'scaler_sha256':sha(MODEL_DIR/'scaler.joblib'),'torch':torch.__version__},
         'checkpoint_config':ckpt['config'], 'checkpoint_classes':ckpt['clases'], 'scaler_features':int(scaler.n_features_in_), 'scaler_mean':list(map(float,scaler.mean_)), 'scaler_scale':list(map(float,scaler.scale_)), 'dataset_label_counts':dict(Counter(MAP.get(str(x).strip().upper(),'unmapped') for x in data.difficulty)),
         'sample_metrics_descriptive_only':{'class_order':CLASES,'classification_report':classification_report(true,pred,labels=CLASES,output_dict=True,zero_division=0),'confusion_matrix':confusion_matrix(true,pred,labels=CLASES).tolist()},'records':records}
    json.dump(out,sys.stdout,ensure_ascii=False,indent=2,allow_nan=False); print()
if __name__=='__main__': main()
