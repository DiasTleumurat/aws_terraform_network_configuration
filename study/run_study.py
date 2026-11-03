"""Run development checks, freeze input hashes, then preserve complete evaluation."""
import argparse
import csv
import hashlib
import importlib.metadata as md
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime,timezone
from pathlib import Path
from bootstrap import ROOT
from detector import analyze

DATA=ROOT/'study'/'data'

def read_csv(path):
    with path.open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))

def write_csv(path,rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def snapshot():
    files=[ROOT/'study'/x for x in ['detector.py','bootstrap.py','generate_cases.py','run_study.py','PROTOCOL.md']]
    files+=list(DATA.rglob('*.tf'))+[DATA/'labels.csv',DATA/'scenarios.csv']
    return {str(p.relative_to(ROOT)).replace('\\','/'):digest(p) for p in sorted(files)}

def metric(rows):
    known=[r for r in rows if r['label']!='unknown']
    tp=sum(r['label']=='1' and r['decision']=='positive' for r in known)
    fp=sum(r['label']=='0' and r['decision']=='positive' for r in known)
    fn=sum(r['label']=='1' and r['decision']!='positive' for r in known)
    tn=sum(r['label']=='0' and r['decision']=='negative' for r in known)
    undecided=sum(r['decision'] in ('unsupported','undetermined') for r in known)
    return {'units':len(known),'TP':tp,'FP':fp,'FN':fn,'TN':tn,'undecided':undecided,
            'undecided_negative':sum(r['label']=='0' and r['decision'] in ('unsupported','undetermined') for r in known),
            'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,
            'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
            'decided_coverage':(len(known)-undecided)/len(known) if known else None}

def main():
    p=argparse.ArgumentParser();p.add_argument('--development-only',action='store_true');p.add_argument('--out',default='study/results')
    args=p.parse_args();out=ROOT/args.out;out.mkdir(parents=True,exist_ok=True)
    if (out/'summary.json').exists(): raise SystemExit('Refusing to overwrite a recorded run. Choose a new --out directory.')
    scenarios=read_csv(DATA/'scenarios.csv');labels=read_csv(DATA/'labels.csv')
    index={(l['scenario'],l['resource'],l['policy']):l for l in labels}
    development=[]
    for s in scenarios:
        if s['split']!='development': continue
        for mode in ['A','B']:
            payload=analyze(ROOT/s['path'],mode)
            for row in payload['results']:
                label=index[(s['scenario'],row['resource'],row['policy'])]
                expected=('unsupported' if mode=='A' and row['policy']=='P2' else 'positive' if label['label']=='1' else 'negative')
                development.append({'scenario':s['scenario'],'mode':mode,'resource':row['resource'],'policy':row['policy'],
                                    'expected':expected,'actual':row['decision'],'pass':row['decision']==expected})
    write_csv(out/'development_checks.csv',development)
    if not all(r['pass'] for r in development): raise SystemExit('Development checks failed; see development_checks.csv')
    if args.development_only:
        print(json.dumps({'development_checks':len(development),'passed':True}));return
    freeze={'time_utc':datetime.now(timezone.utc).isoformat(),'sha256':snapshot()}
    (out/'frozen_manifest.json').write_text(json.dumps(freeze,indent=2),encoding='utf-8')
    packages={n:md.version(n) for n in ['python-hcl2','networkx','checkov','matplotlib']}
    environment={'time_utc':datetime.now(timezone.utc).isoformat(),'python':sys.version,'os':platform.platform(),
                 'processor':platform.processor(),'logical_cpus':os.cpu_count(),'packages':packages,
                 'timing_scope':'warm process: read + parse + checks + optional graph + JSON serialize; excludes startup/imports/result-file writes',
                 'repetitions':7,'warmups_per_mode_case':1}
    (out/'environment.json').write_text(json.dumps(environment,indent=2),encoding='utf-8')
    raw=out/'raw';raw.mkdir(exist_ok=True)
    predictions=[];timings=[]
    for s in scenarios:
        if s['split']=='development':continue
        cid=s['scenario'];path=ROOT/s['path'];baseline={}
        for mode in ['A','B']:
            baseline[mode]=json.dumps(analyze(path,mode),sort_keys=True)
            (raw/f'{cid}_{mode}.json').write_text(baseline[mode],encoding='utf-8')
            for row in json.loads(baseline[mode])['results']:
                label=index[(cid,row['resource'],row['policy'])]
                predictions.append({'scenario':cid,'family':s['family'],'split':s['split'],'mode':mode,
                                    'resource':row['resource'],'policy':row['policy'],'label':label['label'],
                                    'decision':row['decision'],'reason':row['reason']})
        if s['split']!='evaluation':continue
        for rep in range(7):
            order=['A','B'] if rep%2==0 else ['B','A']
            for position,mode in enumerate(order):
                start=time.perf_counter_ns()
                encoded=json.dumps(analyze(path,mode),sort_keys=True)
                elapsed=(time.perf_counter_ns()-start)/1e6
                if encoded!=baseline[mode]:raise RuntimeError('Non-deterministic predictions')
                timings.append({'scenario':cid,'family':s['family'],'mode':mode,'repetition':rep+1,'order':position+1,'milliseconds':elapsed})
    write_csv(out/'predictions.csv',predictions);write_csv(out/'timings.csv',timings)
    evaluated=[r for r in predictions if r['split']=='evaluation']
    metrics={}
    for mode in ['A','B']:
        metrics[mode]={p:metric([r for r in evaluated if r['mode']==mode and (p=='all' or r['policy']==p)]) for p in ['P1','P2','all']}
    medians={m:{} for m in ['A','B']}
    for s in scenarios:
        if s['split']=='evaluation':
            for m in ['A','B']:medians[m][s['scenario']]=statistics.median(r['milliseconds'] for r in timings if r['scenario']==s['scenario'] and r['mode']==m)
    runtime={}
    for m in ['A','B']:
        vs=list(medians[m].values());q=statistics.quantiles(vs,n=4,method='inclusive')
        runtime[m]={'median_ms':statistics.median(vs),'q1_ms':q[0],'q3_ms':q[2],'min_ms':min(vs),'max_ms':max(vs)}
    runtime['paired_median_difference_ms']=statistics.median(medians['B'][s]-medians['A'][s] for s in medians['A'])
    runtime['scenario_medians']=medians
    integrity=snapshot()==freeze['sha256']
    if not integrity:raise RuntimeError('Frozen artifacts changed during evaluation')
    summary={'metrics':metrics,'runtime':runtime,'raw_timing_count':len(timings),'frozen_artifacts_unchanged':integrity,
             'probe_results':[r for r in predictions if r['split']=='probe' and r['policy']=='P2']}
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='runtime'},indent=2))
    print(json.dumps({k:v for k,v in runtime.items() if k!='scenario_medians'},indent=2))

if __name__=='__main__':main()
