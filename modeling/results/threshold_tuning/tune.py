"""Tune thresholds on cached validation probabilities, then evaluate once."""
import argparse
import itertools
import json
import sys
import numpy as np
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, cohen_kappa_score,
                             confusion_matrix, f1_score, precision_recall_fscore_support)

GRID = [0.5, 0.67, 0.8, 1.0, 1.25, 1.5, 2.0]

def metrics(y, pred, classes):
    precision, recall, f1, support = precision_recall_fscore_support(y, pred, labels=np.arange(4), zero_division=0)
    return {'accuracy': float(accuracy_score(y,pred)),
            'macro_f1': float(f1_score(y,pred,average='macro',zero_division=0)),
            'weighted_f1': float(f1_score(y,pred,average='weighted',zero_division=0)),
            'balanced_accuracy': float(balanced_accuracy_score(y,pred)),
            'quadratic_weighted_kappa': float(cohen_kappa_score(y,pred,labels=np.arange(4),weights='quadratic')),
            'per_class': {c: {'precision':float(precision[i]),'recall':float(recall[i]),
                              'f1':float(f1[i]),'support':int(support[i])} for i,c in enumerate(classes)},
            'confusion_matrix':confusion_matrix(y,pred,labels=np.arange(4)).tolist(),
            'predicted_distribution':dict(zip(classes, map(int,np.bincount(pred,minlength=4))))}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--cache', required=True); p.add_argument('--bootstrap',type=int,default=2000); p.add_argument('--seed',type=int,default=42); a=p.parse_args()
    cache=json.load(open(a.cache)); classes=cache['classes']; ids={x:i for i,x in enumerate(classes)}
    partitions={}
    for part in ('validation','evaluation'):
        rows=[r for r in cache['records'] if r['partition']==part]
        partitions[part]=(np.array([ids[r['label']] for r in rows]), np.array([r['probabilities'] for r in rows],dtype=float))
    assert not ({r['id'] for r in cache['records'] if r['partition']=='validation'} & {r['id'] for r in cache['records'] if r['partition']=='evaluation'})
    yv,pv=partitions['validation']
    best=None
    for values in itertools.product(GRID, repeat=3):
        t=np.array((1.0,)+values); pred=np.argmax(pv/t,axis=1)
        # Macro F1 first; then balanced accuracy, minimum recall, and proximity to argmax.
        f=f1_score(yv,pred,average='macro',zero_division=0)
        ba=balanced_accuracy_score(yv,pred)
        rec=precision_recall_fscore_support(yv,pred,labels=np.arange(4),zero_division=0)[1]
        key=(round(float(f),12),round(float(ba),12),round(float(min(rec)),12),-float(np.sum(np.log(t)**2)),tuple(-x for x in t))
        if best is None or key>best[0]: best=(key,t)
    t=best[1]; result={'class_order':classes,'thresholds':dict(zip(classes,map(float,t))),
      'grid':GRID,'anchor':'Easy','optimization':'deterministic grid search; macro-F1, balanced accuracy, minimum class recall, then closeness to equal thresholds',
      'seed':a.seed,'bootstrap_method':'paired stratified percentile bootstrap on evaluation, conditional on selected thresholds',
      'bootstrap_replicates':a.bootstrap,'partitions':{}}
    for part,(y,probs) in partitions.items():
        result['partitions'][part]={'n':len(y),'argmax':metrics(y,np.argmax(probs,axis=1),classes),
          'threshold':metrics(y,np.argmax(probs/t,axis=1),classes)}
    y,probs=partitions['evaluation']; base=np.argmax(probs,axis=1); adjusted=np.argmax(probs/t,axis=1)
    rng=np.random.default_rng(a.seed); values={key:[] for key in ['argmax_macro_f1','threshold_macro_f1','delta_macro_f1','argmax_balanced_accuracy','threshold_balanced_accuracy','delta_balanced_accuracy']}
    by_class=[np.flatnonzero(y==i) for i in range(4)]
    for _ in range(a.bootstrap):
        idx=np.concatenate([rng.choice(g,size=len(g),replace=True) for g in by_class])
        f0=f1_score(y[idx],base[idx],average='macro',zero_division=0); f1=f1_score(y[idx],adjusted[idx],average='macro',zero_division=0)
        b0=balanced_accuracy_score(y[idx],base[idx]); b1=balanced_accuracy_score(y[idx],adjusted[idx])
        for name,val in zip(values,(f0,f1,f1-f0,b0,b1,b1-b0)): values[name].append(float(val))
    result['evaluation_bootstrap_95_percentile']={k:[float(x) for x in np.quantile(v,[.025,.975])] for k,v in values.items()}
    json.dump(result,sys.stdout,indent=2,allow_nan=False); print()
if __name__=='__main__': main()
