"""Notebook displays for recorded or freshly computed detector output."""
import csv
import html
import json
import statistics
from collections import defaultdict
from pathlib import Path

COLORS = {'positive': '#dc4c40', 'negative': '#17866c', 'undetermined': '#d69716',
          'unsupported': '#858d98', 'context': '#447bbe'}


def rows(path):
    with Path(path).open(encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle))


def table(records, columns=None):
    from IPython.display import HTML, display
    if not records:
        return
    columns = columns or list(records[0])
    header = ''.join(f'<th style="text-align:left;padding:8px">{html.escape(k)}</th>' for k in columns)
    body = ''.join('<tr>' + ''.join(
        f'<td style="padding:8px;border-top:1px solid #ddd">{html.escape(str(row.get(k, "")))}</td>'
        for k in columns) + '</tr>' for row in records)
    display(HTML('<div style="overflow-x:auto"><table style="border-collapse:collapse">'
                 f'<thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>'))


def dependency_graph(payload, scenario):
    import plotly.graph_objects as go
    nodes, edges = payload['graph']['nodes'], payload['graph']['edges']
    levels = {'aws_instance': 0, 'aws_security_group': 1, 'aws_subnet': 1,
              'aws_route_table_association': 2, 'aws_route_table': 3,
              'aws_internet_gateway': 4, 'aws_vpc': 5}
    grouped = defaultdict(list)
    for node in nodes:
        grouped[levels.get(node.split('.')[0], 3)].append(node)
    positions = {node: (index - (len(group) - 1) / 2, -level)
                 for level, group in grouped.items() for index, node in enumerate(sorted(group))}
    decisions = {r['resource']: r for r in payload['results']}
    figure = go.Figure()
    for edge in edges:
        x1, y1 = positions[edge['source']]
        x2, y2 = positions[edge['target']]
        detail = f"{edge['source']} → {edge['target']}<br>{edge['attribute']}"
        figure.add_trace(go.Scatter(x=[x1, x2], y=[y1, y2], mode='lines',
            line=dict(color='#b8c4d2', width=1.5), hoverinfo='skip', showlegend=False))
        figure.add_trace(go.Scatter(x=[.45*x1+.55*x2], y=[.45*y1+.55*y2],
            mode='markers', marker=dict(size=11, color='#b8c4d2', opacity=.45),
            text=[detail], hovertemplate='%{text}<extra></extra>', showlegend=False))
        figure.add_annotation(x=.24*x1+.76*x2, y=.24*y1+.76*y2,
            ax=.40*x1+.60*x2, ay=.40*y1+.60*y2, xref='x', yref='y', axref='x', ayref='y',
            text='', showarrow=True, arrowhead=2, arrowsize=1.2, arrowcolor='#93a3b8')
    short = lambda node: node.replace('aws_', '').replace('route_table_association', 'route_association').replace('.', '<br>')
    for decision in COLORS:
        group = [node for node in nodes if decisions.get(node, {}).get('decision', 'context') == decision]
        if not group:
            continue
        details = []
        for node in group:
            row = decisions.get(node)
            details.append(node + ('<br>' + row['policy'] + ': ' + row['decision'] + '<br>' +
                row['reason'] if row else '<br>Resource referenced by the configuration'))
        figure.add_trace(go.Scatter(x=[positions[n][0] for n in group],
            y=[positions[n][1] for n in group], mode='markers+text',
            marker=dict(size=26, color=COLORS[decision], line=dict(width=2, color='white')),
            text=[short(n) for n in group], textposition='top center',
            customdata=details, hovertemplate='%{customdata}<extra></extra>',
            name=decision, textfont=dict(size=12)))
    figure.update_layout(title=f'{scenario}: resource references and mode B decisions',
        template='plotly_white', height=660, margin=dict(l=50, r=50, t=85, b=45),
        xaxis=dict(visible=False, range=[-2.2, 2.2]),
        yaxis=dict(visible=False, range=[-5.5, .8]),
        legend=dict(orientation='h', y=-.02, x=.5, xanchor='center'),
        hovermode='closest')
    return figure


def metrics_table(summary):
    records = []
    for policy in ['P1', 'P2', 'all']:
        for mode in ['A', 'B']:
            m = summary['metrics'][mode][policy]
            records.append(dict(policy=policy, mode=mode, TP=m['TP'], FP=m['FP'],
                FN=m['FN'], TN=m['TN'], undecided=m['undecided'],
                precision='N/A' if m['precision'] is None else f"{m['precision']:.1%}",
                recall=f"{m['recall']:.1%}", F1=f"{m['f1']:.1%}",
                coverage=f"{m['decided_coverage']:.1%}"))
    table(records)


def result_charts(result_dir, title):
    import matplotlib.pyplot as plt
    summary = json.loads((Path(result_dir) / 'summary.json').read_text())
    predictions = [r for r in rows(Path(result_dir) / 'predictions.csv') if r['split'] == 'evaluation']
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), layout='constrained')
    for index, policy in enumerate(['P1', 'P2']):
        ax = axes[index]
        bottom = [0, 0]
        for decision in ['positive', 'negative', 'undetermined', 'unsupported']:
            count = [sum(r['mode'] == mode and r['policy'] == policy and r['decision'] == decision
                         for r in predictions) for mode in ['A', 'B']]
            bars = ax.bar(['A: attributes', 'B: relationships'], count, bottom=bottom,
                          color=COLORS[decision], label=decision)
            for bar, number, base in zip(bars, count, bottom):
                if number:
                    ax.text(bar.get_x()+bar.get_width()/2, base+number/2, str(number),
                            ha='center', va='center', color='white', fontweight='bold')
            bottom = [base+number for base, number in zip(bottom, count)]
        ax.set_title(policy + (' — security groups (48 units)' if policy == 'P1' else ' — instances (24 units)'))
        ax.set_ylabel('Decision count')
        ax.spines[['top', 'right']].set_visible(False)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='outside lower center', ncols=4, frameon=False)
    fig.suptitle(title)
    return fig


def runtime_chart(original, fresh):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), layout='constrained')
    for ax, folder, label in zip(axes, [original, fresh], ['Original recorded run', 'New notebook run']):
        measurements = rows(Path(folder) / 'timings.csv')
        values = []
        for mode in ['A', 'B']:
            groups = defaultdict(list)
            for row in measurements:
                if row['mode'] == mode:
                    groups[row['scenario']].append(float(row['milliseconds']))
            values.append([statistics.median(group) for group in groups.values()])
        box = ax.boxplot(values, tick_labels=['A', 'B'], patch_artist=True,
                         medianprops=dict(color='#111827', linewidth=2))
        for item, color in zip(box['boxes'], ['#7ba6d8', '#65b4a3']):
            item.set_facecolor(color)
        ax.set_title(label)
        ax.set_ylabel('Warm runtime, ms (scenario medians)')
        ax.spines[['top', 'right']].set_visible(False)
    fig.suptitle('24 paired scenarios; 7 repetitions per mode and scenario\nSeparate scales: different machines and environments')
    return fig
