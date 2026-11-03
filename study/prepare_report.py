"""Derive report tables and figures from preserved outputs, without rerunning scans."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from bootstrap import ROOT
from run_study import metric, read_csv, write_csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def main():
    result=ROOT/'study/results'
    ref=ROOT/'study/reference_results'
    report=ROOT/'report'
    summary=json.loads((result/'summary.json').read_text())
    labels=read_csv(ROOT/'study/data/labels.csv')
    checkov=[]
    for label in labels:
        if label['split']!='evaluation' or label['policy']!='P1':continue
        raw=json.loads((ref/(label['scenario']+'_checkov.json')).read_text())
        assert raw['summary']['parsing_errors']==0,raw['summary']
        matches=[]
        for category,decision in [('failed_checks','positive'),('passed_checks','negative')]:
            for check in raw['results'][category]:
                if check['resource']==label['resource'] and check['check_id']=='CKV_AWS_24':
                    matches.append(decision)
        assert len(matches)==1,(label,matches)
        checkov.append({**label,'mode':'Checkov CKV_AWS_24','decision':matches[0]})
    write_csv(ref/'checkov_predictions.csv',checkov)
    cm=metric(checkov)
    (ref/'checkov_metrics.json').write_text(json.dumps(cm,indent=2))
    print('Checkov P1:',json.dumps(cm))
    validation=json.loads((ref/'validation_summary.json').read_text())
    M=summary['metrics'];rt=summary['runtime'];p2=M['B']['P2']
    macros={'BExposureTP':p2['TP'],'BExposureRecall':f"{100*p2['recall']:.1f}",
            'BExposureFOne':f"{100*p2['f1']:.1f}",'BExposureCoverage':f"{100*p2['decided_coverage']:.1f}",
            'ATime':f"{rt['A']['median_ms']:.3f}",'BTime':f"{rt['B']['median_ms']:.3f}",
            'TimeDelta':f"{rt['paired_median_difference_ms']:.3f}",'CheckovUnits':cm['units'],
            'PoneTP':M['A']['P1']['TP'],'PoneTN':M['A']['P1']['TN'],
            'AOverallRecall':f"{100*M['A']['all']['recall']:.1f}",'BOverallRecall':f"{100*M['B']['all']['recall']:.1f}",
            'PythonVersion':sys.version.split()[0],'ValidatedCases':sum(x['valid'] for x in validation),
            'TimingCount':summary['raw_timing_count']}
    (report/'results_macros.tex').write_text('\n'.join('\\newcommand{\\'+k+'}{'+str(v)+'}' for k,v in macros.items())+'\n')
    tex=r"""\begin{table*}[t]
\centering
\caption{Evaluation by policy and mode. P1 has 48 units, P2 has 24, and both policies have 72. P, R, and C denote precision, recall, and decided coverage. U counts all undecided cases and overlaps FN when the reference label is positive; undecided negatives are not TN.}
\label{tab:metrics}
\begin{tabular}{llrrrrrrrrr}
\toprule
Policy & Mode & TP & FP & FN & TN & U & P (\%) & R (\%) & F1 (\%) & C (\%)\\
\midrule
"""
    # Checkov's port-22 predicate is broader than P1 for UDP; preserve raw
    # label comparison above, but do not rank it in the matched-policy table.
    rows=[('P1','A and B',M['A']['P1']),('P2','A',M['A']['P2']),('P2','B',M['B']['P2']),('Both','A',M['A']['all']),('Both','B',M['B']['all'])]
    for policy,mode,values in rows:
        numbers=[str(values[k]) for k in ['TP','FP','FN','TN','undecided']]
        numbers += ['N/A' if values[k] is None else f"{100*values[k]:.1f}" for k in ['precision','recall','f1','decided_coverage']]
        tex+=' & '.join([policy,mode,*numbers])+r'\\'+'\n'
    tex+=r'\bottomrule'+'\n'+r'\end{tabular}'+'\n'+r'\end{table*}'+'\n'
    (report/'metrics_table.tex').write_text(tex)
    tex=r"""\begin{table}[h]
\centering
\caption{Warm-process time across 24 scenario medians, seven runs per mode and scenario. IQR endpoints are the 25th and 75th percentiles.}
\label{tab:runtime}
\begin{tabular}{lrr}
\toprule
Mode & Median (ms) & IQR (ms)\\
\midrule
"""
    for mode in ['A','B']:
        v=rt[mode];tex+=f"{mode} & {v['median_ms']:.3f} & {v['q1_ms']:.3f}--{v['q3_ms']:.3f}"+r'\\'+'\n'
    tex+=r'\bottomrule'+'\n'+r'\end{tabular}'+'\n'+r'\end{table}'+'\n'
    (report/'runtime_table.tex').write_text(tex)
    pred=read_csv(result/'predictions.csv')
    counts={m:Counter(x['decision'] for x in pred if x['split']=='evaluation' and x['policy']=='P2' and x['mode']==m) for m in ['A','B']}
    # Author at the final IEEE column width so labels remain legible in print.
    fig,ax=plt.subplots(figsize=(3.5,2.2))
    fig.subplots_adjust(left=0.24,right=0.98,top=0.97,bottom=0.40)
    colors={'positive':'#23506D','negative':'#85A4B4','undetermined':'#B8B8B8','unsupported':'#E3E3E3'}
    left=[0,0]
    for key in ['positive','negative','undetermined','unsupported']:
        vals=[counts[m][key] for m in ['A','B']]
        ax.barh(['Mode A','Mode B'],vals,left=left,label=key.capitalize(),color=colors[key],edgecolor='white',linewidth=0.6)
        for i,n in enumerate(vals):
            if n:ax.text(left[i]+n/2,i,str(n),ha='center',va='center',color='white' if key=='positive' else 'black',fontsize=8)
        left=[a+b for a,b in zip(left,vals)]
    ax.set_xlim(0,24);ax.set_xticks([0,4,8,12,16,20,24]);ax.set_xlabel('Evaluation instances (count)',fontsize=8);ax.set_ylabel('Analysis mode',fontsize=8)
    ax.tick_params(labelsize=8)
    ax.invert_yaxis();ax.spines[['top','right']].set_visible(False)
    fig.legend(*ax.get_legend_handles_labels(),loc='lower center',
               bbox_to_anchor=(0.58,0.01),ncol=2,frameon=False,fontsize=8)
    (report/'figures').mkdir(exist_ok=True)
    fig.savefig(report/'figures/decisions.pdf')
    fig.savefig(report/'figures/decisions.png',dpi=220)
    plt.close(fig)
    print('Report tables, macros, and figure regenerated from recorded evidence.')

if __name__=='__main__':main()
