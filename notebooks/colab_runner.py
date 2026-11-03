"""Run the frozen detector in a separate process, away from notebook imports.

This lightweight runner reuses the original detector, scoring, and hash snapshot.
It measures a new run; it does not rerun Terraform validation or Checkov.
"""
import argparse
import importlib.metadata as metadata
import json
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'study'))
from detector import analyze
from run_study import metric, read_csv, snapshot, write_csv


def run(out):
    if out.exists():
        raise SystemExit('Choose a new output directory; existing runs are preserved.')
    scenarios = read_csv(ROOT / 'study/data/scenarios.csv')
    labels = read_csv(ROOT / 'study/data/labels.csv')
    index = {(r['scenario'], r['resource'], r['policy']): r['label'] for r in labels}
    original = json.loads((ROOT / 'study/results/frozen_manifest.json').read_text())
    before = snapshot()
    if before != original['sha256']:
        raise SystemExit('Frozen input hashes differ from the original experiment.')
    checks = []
    for case in scenarios:
        if case['split'] != 'development':
            continue
        for mode in ['A', 'B']:
            for row in analyze(ROOT / case['path'], mode)['results']:
                label = index[(case['scenario'], row['resource'], row['policy'])]
                expected = ('unsupported' if mode == 'A' and row['policy'] == 'P2'
                            else 'positive' if label == '1' else 'negative')
                checks.append(dict(scenario=case['scenario'], mode=mode,
                                   resource=row['resource'], policy=row['policy'],
                                   expected=expected, actual=row['decision'],
                                   passed=expected == row['decision']))
    assert len(checks) == 48 and all(r['passed'] for r in checks)
    out.mkdir(parents=True)
    (out / 'raw').mkdir()
    write_csv(out / 'development_checks.csv', checks)
    environment = {
        'time_utc': datetime.now(timezone.utc).isoformat(),
        'python': sys.version, 'os': platform.platform(),
        'packages': {name: metadata.version(name) for name in ['python-hcl2', 'networkx']},
        'runner': 'notebooks/colab_runner.py',
        'reference_tools_rerun': False,
        'repetitions': 7,
        'timing_scope': 'warm process: read + parse + checks + optional graph + JSON serialize',
    }
    predictions, timings = [], []
    for case in scenarios:
        if case['split'] == 'development':
            continue
        case_id = case['scenario']
        path = ROOT / case['path']
        baseline = {}
        for mode in ['A', 'B']:
            baseline[mode] = json.dumps(analyze(path, mode), sort_keys=True)
            (out / 'raw' / f'{case_id}_{mode}.json').write_text(baseline[mode], encoding='utf-8')
            for row in json.loads(baseline[mode])['results']:
                predictions.append(dict(scenario=case_id, family=case['family'],
                    split=case['split'], mode=mode, resource=row['resource'],
                    policy=row['policy'], label=index[(case_id, row['resource'], row['policy'])],
                    decision=row['decision'], reason=row['reason']))
        if case['split'] != 'evaluation':
            continue
        for rep in range(7):
            for order, mode in enumerate(['A', 'B'] if rep % 2 == 0 else ['B', 'A']):
                start = time.perf_counter_ns()
                encoded = json.dumps(analyze(path, mode), sort_keys=True)
                elapsed = (time.perf_counter_ns() - start) / 1e6
                assert encoded == baseline[mode], 'Non-deterministic output'
                timings.append(dict(scenario=case_id, family=case['family'], mode=mode,
                                    repetition=rep + 1, order=order + 1, milliseconds=elapsed))
    evaluated = [r for r in predictions if r['split'] == 'evaluation']
    metrics = {mode: {policy: metric([r for r in evaluated if r['mode'] == mode
                and (policy == 'all' or r['policy'] == policy)])
                for policy in ['P1', 'P2', 'all']} for mode in ['A', 'B']}
    medians = {mode: {case['scenario']: statistics.median(r['milliseconds'] for r in timings
                         if r['mode'] == mode and r['scenario'] == case['scenario'])
                         for case in scenarios if case['split'] == 'evaluation'}
                         for mode in ['A', 'B']}
    runtime = {}
    for mode in ['A', 'B']:
        values = list(medians[mode].values())
        q = statistics.quantiles(values, n=4, method='inclusive')
        runtime[mode] = dict(median_ms=statistics.median(values), q1_ms=q[0], q3_ms=q[2])
    runtime['scenario_medians'] = medians
    runtime['paired_median_difference_ms'] = statistics.median(
        medians['B'][case] - medians['A'][case] for case in medians['A'])
    assert snapshot() == before, 'Frozen inputs changed during evaluation'
    original_predictions = read_csv(ROOT / 'study/results/predictions.csv')
    keys = ['scenario', 'mode', 'resource', 'policy', 'label', 'decision', 'reason']
    compare = lambda rows: sorted(tuple(str(r[k]) for k in keys) for r in rows)
    summary = dict(metrics=metrics, runtime=runtime, raw_timing_count=len(timings),
                   development_checks_passed=len(checks), frozen_artifacts_unchanged=True,
                   predictions_match_original=compare(predictions) == compare(original_predictions),
                   reference_tools_rerun=False)
    write_csv(out / 'predictions.csv', predictions)
    write_csv(out / 'timings.csv', timings)
    for name, data in [('environment.json', environment), ('summary.json', summary),
                       ('frozen_manifest.json', {'sha256': before})]:
        (out / name).write_text(json.dumps(data, indent=2), encoding='utf-8')
    print(json.dumps({'output': str(out), 'development_checks_passed': len(checks),
                      'raw_timing_count': len(timings),
                      'predictions_match_original': summary['predictions_match_original']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True)
    run((ROOT / parser.parse_args().out).resolve())
