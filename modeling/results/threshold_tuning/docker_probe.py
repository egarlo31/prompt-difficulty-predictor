"""Smoke-test live API on port 8001; JSON on stdout, failures raise."""
import argparse
import json
import urllib.request

p=argparse.ArgumentParser()
p.add_argument('--url',default='http://127.0.0.1:8001')
p.add_argument('--policy',choices=('argmax','threshold'),required=True)
a=p.parse_args()
prompts=['Write a function that returns the sum of two integers.',
         'Count Hamiltonian paths in a directed graph using bitmask dynamic programming.',
         'Find the shortest path in a weighted graph using Dijkstra algorithm.']
with urllib.request.urlopen(a.url+'/api/v1/health',timeout=10) as f:
    health=json.load(f)
assert health['status']=='ok'
results=[]
for prompt in prompts:
    request=urllib.request.Request(a.url+'/api/v1/predict',data=json.dumps({'prompt':prompt}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=180) as f:
        response=json.load(f)
    assert response['predictor']=='neural' and response['estimated_success_rate'] is None
    results.append({'prompt':prompt,'response':response})
expected='Easy' if a.policy=='argmax' else 'Medium'
assert results[1]['response']['difficulty']==expected, results[1]
print(json.dumps({'policy':a.policy,'health':health,'results':results},indent=2,ensure_ascii=False))
