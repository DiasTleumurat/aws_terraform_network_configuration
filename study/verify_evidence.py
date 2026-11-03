"""Audit saved evidence without rescanning fixtures or changing original results."""
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def csvrows(path):
    with path.open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))

def main():
    results=ROOT/'study/results';references=ROOT/'study/reference_results'
    freeze=json.loads((results/'frozen_manifest.json').read_text())
    for name,expected in freeze['sha256'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,('Hash mismatch',name)
    labels=csvrows(ROOT/'study/data/labels.csv')
    scenarios=csvrows(ROOT/'study/data/scenarios.csv')
    assert len(scenarios)==36 and len({r['scenario'] for r in scenarios})==36
    assert len(labels)==108
    assert all(len({r['split'] for r in scenarios if r['family']==family})==1 for family in {r['family'] for r in scenarios})
    predictions=csvrows(results/'predictions.csv')
    summary=json.loads((results/'summary.json').read_text())
    assert len(predictions)==168
    for row in predictions:
        raw=json.loads((results/'raw'/f"{row['scenario']}_{row['mode']}.json").read_text())
        hit=[x for x in raw['results'] if x['resource']==row['resource'] and x['policy']==row['policy']]
        assert len(hit)==1 and hit[0]['decision']==row['decision']
    evaluated=[r for r in predictions if r['split']=='evaluation']
    for mode in ['A','B']:
        for policy in ['P1','P2','all']:
            rows=[r for r in evaluated if r['mode']==mode and (policy=='all' or r['policy']==policy)]
            actual=summary['metrics'][mode][policy]
            tp=sum(r['label']=='1' and r['decision']=='positive' for r in rows)
            fp=sum(r['label']=='0' and r['decision']=='positive' for r in rows)
            fn=sum(r['label']=='1' and r['decision']!='positive' for r in rows)
            tn=sum(r['label']=='0' and r['decision']=='negative' for r in rows)
            u=sum(r['decision'] not in ['positive','negative'] for r in rows)
            assert [tp,fp,fn,tn,u]==[actual[k] for k in ['TP','FP','FN','TN','undecided']]
            computed={'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,
                      'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,'decided_coverage':(len(rows)-u)/len(rows)}
            for k,v in computed.items():
                assert actual[k] is None if v is None else math.isclose(v,actual[k],rel_tol=1e-12)
    timings=csvrows(results/'timings.csv');assert len(timings)==336
    for mode in ['A','B']:
        medians={}
        for case in [r['scenario'] for r in scenarios if r['split']=='evaluation']:
            t=[float(r['milliseconds']) for r in timings if r['scenario']==case and r['mode']==mode]
            assert len(t)==7 and min(t)>0
            medians[case]=statistics.median(t)
        assert medians==summary['runtime']['scenario_medians'][mode]
        assert statistics.median(medians.values())==summary['runtime'][mode]['median_ms']
    reference_rows=csvrows(references/'checkov_predictions.csv')
    assert len(reference_rows)==48
    disagreements=[r for r in reference_rows if (r['decision']=='positive')!=(r['label']=='1')]
    assert [(r['scenario'],r['resource']) for r in disagreements]==[('E02_b','aws_security_group.main')]
    validations=json.loads((references/'validation_summary.json').read_text())
    assert len(validations)==36 and all(r['valid'] and r['error_count']==0 and r['warning_count']==0 for r in validations)
    assert len(list((results/'raw').glob('*.json')))==56
    print(json.dumps({'audit':'PASS','frozen_files':len(freeze['sha256']),'configurations':36,
                      'raw_prototype_outputs':56,'timings':336,'reference_units':48,
                      'documented_reference_disagreements':1,'terraform_valid':36},indent=2))

if __name__=='__main__':main()
