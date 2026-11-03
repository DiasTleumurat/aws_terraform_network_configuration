"""Validate fixtures and save Checkov's unedited output in isolated processes."""
import argparse
import concurrent.futures
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--terraform',default=str(ROOT/'.tools'/'terraform.exe'));ap.add_argument('--out',default='study/reference_results');a=ap.parse_args()
    out=ROOT/a.out;out.mkdir(parents=True,exist_ok=True)
    with (ROOT/'study/data/scenarios.csv').open(encoding='utf-8') as f: scenarios=list(csv.DictReader(f))
    base=ROOT/'study/data/development/D01_a'
    env=os.environ.copy();env['TF_DATA_DIR']=str(base/'.terraform');env['CHECKPOINT_DISABLE']='1';env['TF_IN_AUTOMATION']='1'
    env['PYTHONPATH']=str(ROOT/'.deps');env['BC_SKIP_MAPPING']='TRUE';env['LOG_LEVEL']='ERROR';env['PYTHONIOENCODING']='utf-8';env['AWS_EC2_METADATA_DISABLED']='true'
    validation=[]
    for s in scenarios:
        folder=(ROOT/s['path']).parent
        if folder!=base: shutil.copyfile(base/'.terraform.lock.hcl',folder/'.terraform.lock.hcl')
        scan=subprocess.run([a.terraform,'-chdir='+str(folder),'validate','-json'],capture_output=True,text=True,encoding='utf-8',env=env,timeout=90)
        (out/(s['scenario']+'_terraform.json')).write_text(scan.stdout,encoding='utf-8')
        (out/(s['scenario']+'_terraform.stderr.txt')).write_text(scan.stderr,encoding='utf-8')
        report=json.loads(scan.stdout)
        validation.append({'scenario':s['scenario'],'valid':report['valid'],'error_count':report['error_count'],'warning_count':report['warning_count'],'exit_code':scan.returncode})
    (out/'validation_summary.json').write_text(json.dumps(validation,indent=2),encoding='utf-8')
    print('Terraform valid:',sum(v['valid'] for v in validation),'/',len(validation),flush=True)
    if not all(v['valid'] for v in validation):raise SystemExit('Validation failure; inspect raw reports before evaluation')
    def reference(s):
        cmd=[sys.executable,str(ROOT/'.deps/bin/checkov'),'-d',str((ROOT/s['path']).parent),'--framework','terraform','--check','CKV_AWS_24','--skip-download','--download-external-modules','false','-o','json']
        r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',env=env,timeout=180)
        (out/(s['scenario']+'_checkov.json')).write_text(r.stdout,encoding='utf-8')
        (out/(s['scenario']+'_checkov.stderr.txt')).write_text(r.stderr,encoding='utf-8')
        result={'scenario':s['scenario'],'command':cmd,'exit_code':r.returncode}
        try: result['summary']=json.loads(r.stdout)['summary']
        except (ValueError,KeyError): result['error']='No expected JSON summary'
        return result
    selected=[s for s in scenarios if s['split']=='evaluation']
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: refs=list(pool.map(reference,selected))
    (out/'checkov_runs.json').write_text(json.dumps(refs,indent=2),encoding='utf-8')
    bad=[r for r in refs if r['exit_code'] not in (0,1) or 'error' in r]
    print('Checkov completed:',len(refs)-len(bad),'/',len(refs),flush=True)
    if bad:print(json.dumps(bad,indent=2));raise SystemExit(1)

if __name__=='__main__':main()
