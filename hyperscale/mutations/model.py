# SPDX-License-Identifier: GPL-2.0-only
"""Prespecified mutation-effect classifier. No prediction approves a repair."""
import collections,gzip,hashlib,json,struct
from pathlib import Path
import numpy as np
import sklearn
from sklearn.tree import DecisionTreeClassifier
PARAMETERS=dict(max_depth=6,min_samples_leaf=8,class_weight='balanced',random_state=20261231)
def load(p):return json.loads(p.read_text())
def read_rows(p):
 with gzip.open(p,'rt') as f:return [json.loads(s) for s in f]
def save(p,v):
 with p.open('x') as f:json.dump(v,f,indent=2,sort_keys=True);f.write('\n')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(ok,message):
 if not ok:raise AssertionError(message)
def metrics(y,p):
 counts=collections.Counter(zip(y,p));tp=counts[1,1];tn=counts[0,0];fp=counts[0,1];fn=counts[1,0];pos=tp+fn;neg=tn+fp
 return dict(rows=len(y),positive=pos,negative=neg,raw_accuracy=(tp+tn)/len(y),balanced_accuracy=(tp/pos+tn/neg)/2 if pos and neg else None,positive_recall=tp/pos if pos else None,negative_recall=tn/neg if neg else None,confusion=dict(tp=tp,tn=tn,fp=fp,fn=fn))
def export(model,names):
 t=model.tree_
 return dict(classes=model.classes_.tolist(),feature_names=names,parameters=model.get_params(),children_left=t.children_left.tolist(),children_right=t.children_right.tolist(),feature=t.feature.tolist(),threshold=t.threshold.tolist(),value=t.value.tolist(),n_node_samples=t.n_node_samples.tolist())
def predict(tree,row):
 node=0
 while tree['children_left'][node]!=-1:
  v=row[tree['feature_names'][tree['feature'][node]]];v=struct.unpack('f',struct.pack('f',v))[0]
  node=tree['children_left'][node] if v<=tree['threshold'][node] else tree['children_right'][node]
 values=tree['value'][node][0];return int(tree['classes'][max(range(len(values)),key=lambda i:values[i])])
def run(out):
 out=Path(out);protocol=load(out/'PROTOCOL.json');check(protocol['model']['parameters']==PARAMETERS,'frozen model settings')
 candidates=read_rows(out/'candidates.jsonl.gz');labels=read_rows(out/'full/labels.jsonl.gz');folds=load(out/'SPLITS.json');folder=out/'model';folder.mkdir()
 names=sorted(candidates[0]['features']);check(len(names)==10,'ten source-expression features')
 check(all(sorted(c['features'])==names and c['id']==i and c['source_sha256']==labels[i]['source_sha256'] for i,c in enumerate(candidates)),'input/outcome binding')
 y=np.array([int(r['oracle_killed']) for r in labels]);x=np.array([[c['features'][n] for n in names] for c in candidates]);allids=set(range(len(candidates)));records=[];predictions=[]
 for fold in folds:
  test=fold['test_ids'];train=sorted(allids-set(test));check(train and test and not set(train)&set(test),'separate train/test IDs')
  if fold['regime']=='family':check({candidates[i]['family'] for i in test}.isdisjoint({candidates[i]['family'] for i in train}),'family holdout')
  if fold['regime']=='operator':check({candidates[i]['operator'] for i in test}.isdisjoint({candidates[i]['operator'] for i in train}),'operator holdout')
  tree=DecisionTreeClassifier(**PARAMETERS).fit(x[train],y[train]);serialized=export(tree,names);save(folder/(fold['name']+'.json'),serialized);serialized=load(folder/(fold['name']+'.json'))
  expected=tree.predict(x[test]).tolist();actual=[predict(serialized,candidates[i]['features']) for i in test];check(actual==expected,'float32 saved-tree replay')
  majority=int(sum(y[train])>len(train)/2);truth=y[test].tolist();zero=[0]*len(test);maj=[majority]*len(test)
  record=dict(name=fold['name'],regime=fold['regime'],train_rows=len(train),test_rows=len(test),training_positive=int(sum(y[train])),training_majority=majority,model=metrics(truth,actual),zero_change=metrics(truth,zero),training_majority_baseline=metrics(truth,maj),model_sha256=sha(folder/(fold['name']+'.json')))
  record['beats_zero_raw']=record['model']['raw_accuracy']>record['zero_change']['raw_accuracy'];record['beats_training_majority_raw']=record['model']['raw_accuracy']>record['training_majority_baseline']['raw_accuracy'];records.append(record)
  for i,truth_value,prediction in zip(test,truth,actual,strict=True):predictions.append(dict(fold=fold['name'],regime=fold['regime'],id=i,source_sha256=candidates[i]['source_sha256'],observed_oracle_killed=truth_value,prediction=prediction,zero_change_prediction=0,training_majority_prediction=majority,verified=False))
 aggregate={}
 for regime in ['family','operator','digest']:
  own=[r for r in predictions if r['regime']==regime];truth=[r['observed_oracle_killed'] for r in own]
  aggregate[regime]=dict(model=metrics(truth,[r['prediction'] for r in own]),zero_change=metrics(truth,[0]*len(own)),training_majority=metrics(truth,[r['training_majority_prediction'] for r in own]),scope='Regimes reuse the same candidate sources; this is not additional independent evidence.')
 with (folder/'heldout-predictions.jsonl.gz').open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as zipped:
  for r in predictions:zipped.write((json.dumps(r,sort_keys=True)+'\n').encode())
 final=DecisionTreeClassifier(**PARAMETERS).fit(x,y);save(folder/'model.json',export(final,names));saved=load(folder/'model.json');check([predict(saved,c['features']) for c in candidates]==final.predict(x).tolist(),'final saved-tree replay')
 save(folder/'RESULTS.json',dict(protocol_sha256=sha(out/'PROTOCOL.json'),candidate_features_sha256=sha(out/'candidates.jsonl.gz'),labels_sha256=sha(out/'full/labels.jsonl.gz'),parameters=PARAMETERS,feature_names=names,folds=records,aggregate_by_regime=aggregate,serialized_heldout_predictions_reproduced=len(predictions),final_checkpoint_rows=len(candidates),final_checkpoint_is_not_heldout=True,model_sha256=sha(folder/'model.json'),versions=dict(numpy=np.__version__,sklearn=sklearn.__version__),scope='Unverified prediction of authored finite-state mutation-oracle outcomes. Not CVE labels, security correctness, repair approval, new-family transfer or performance forecasts. The source-digest split has neighboring literals in training; family/operator holdouts retain all failures.'))
