"""Build a portable Colab notebook with an embedded, byte-preserved study snapshot.

Run from any working directory: python notebooks/build_notebook.py
Only this builder changes the generated notebook. Original study files stay frozen.
"""
import base64
import hashlib
import io
import json
import subprocess
import textwrap
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cells = []


def markdown(source):
    cells.append(dict(cell_type='markdown', metadata={},
                      source=textwrap.dedent(source).strip().splitlines(keepends=True)))


def code(source, form=False):
    cells.append(dict(cell_type='code', execution_count=None, outputs=[],
                      metadata={'cellView': 'form'} if form else {},
                      source=textwrap.dedent(source).strip().splitlines(keepends=True)))


paths = subprocess.check_output(['git', 'ls-files', '-z', '--', 'study'], cwd=ROOT).decode().split('\0')
paths = sorted([name for name in paths if name] + ['notebooks/colab_runner.py', 'notebooks/colab_visuals.py'])
buffer = io.BytesIO()
with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    for name in paths:
        entry = zipfile.ZipInfo(name, date_time=(2026, 10, 25, 0, 0, 0))
        entry.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(entry, (ROOT / name).read_bytes())
payload = buffer.getvalue()
digest = hashlib.sha256(payload).hexdigest()
source_commit = subprocess.check_output(['git', 'log', '-1', '--format=%H', '--', 'study'], cwd=ROOT).decode().strip()
encoded = base64.b64encode(payload).decode()
scenario_ids = [row.split(',')[0] for row in (ROOT / 'study/data/scenarios.csv').read_text().splitlines()[1:]]

markdown('''
    # AWS Terraform configuration analysis — interactive experiment

    **Dias Tleumurat (242048) · Serik Abay (242627) · CS-2407**

    Research Methods and Tools, Assignment 4. Research on Methods for Identifying Cloud
    Infrastructure Vulnerabilities Based on Configuration Analysis.

    **Start:** choose **Runtime → Run all** (CPU is enough). The notebook installs dependencies,
    verifies the original evidence, analyzes a selected configuration, shows an interactive
    resource graph, and executes a new pilot run with charts. Afterward, choose another
    `scenario` in section 3 and rerun that cell. The explanations are in English for the defense.

    The code, fixtures, labels, and recorded results are embedded in this notebook. Running it
    requires no GitHub token, repository clone, Google Drive mount, or AWS credentials.
    If GitHub access prevents opening the notebook in Colab, download this `.ipynb` and use
    **File → Upload notebook**. See [Colab's official import instructions](https://research.google.com/colaboratory/faq.html#using-colab).

    **What the colors mean:** red = positive policy finding; green = negative within the policy's
    scope; amber = undetermined; gray = unsupported; blue = context resource. An arrow means
    “this resource references that resource”; it does not mean network traffic flows that way.
    A green resource is not a claim that the entire infrastructure is secure.

    The original experiment uses **36 constructed fixtures**: 8 development, 24 evaluation,
    and 4 uncertainty probes. The notebook keeps **original recorded evidence** and **new
    measurements** separate. Terraform validation and Checkov results are displayed as saved
    evidence; these external tools are not rerun here.
''')
markdown(f'''
    ## 1. Load the study and install dependencies

    The embedded study comes from commit `{source_commit[:12]}`. The full bundle's SHA-256 is
    `{digest}`. The next section also checks all 43 hashes in the original research manifest.
    The parser runs in a separate Python process so notebook imports cannot replace its pinned
    `python-hcl2` and NetworkX versions. The one-time installation requires internet access.
''')
code('''
    #@title Load embedded study and dependencies
    import base64, hashlib, importlib.util, io, json, os, subprocess, sys, tempfile, zipfile
    from pathlib import Path, PurePosixPath
    from importlib import metadata

    child_env = os.environ.copy()
    child_env.pop("PYTHONPATH", None)

    BUNDLE_SHA256 = "__DIGEST__"
    BUNDLE_BASE64 = "__PAYLOAD__"
    archive_bytes = base64.b64decode(BUNDLE_BASE64)
    assert hashlib.sha256(archive_bytes).hexdigest() == BUNDLE_SHA256
    workspace = Path(os.environ.get("RMT_COLAB_WORKSPACE", "/content" if Path("/content").is_dir() else tempfile.gettempdir()))
    PROJECT = workspace / ("rmt_colab_" + BUNDLE_SHA256[:12])
    PROJECT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        for entry in archive.infolist():
            parts = PurePosixPath(entry.filename)
            assert not parts.is_absolute() and ".." not in parts.parts and ":" not in entry.filename
            target = PROJECT.joinpath(*parts.parts)
            expected = archive.read(entry)
            if target.exists() and target.read_bytes() != expected:
                raise RuntimeError("An extracted study file was edited: " + str(target) + ". Use a fresh workspace to preserve your edits.")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(expected)
    parser_target = PROJECT / ".deps/prototype"
    installed_marker = parser_target / ".installation_complete"
    if not installed_marker.exists():
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
            "--target", str(parser_target), "-r", str(PROJECT / "study/requirements-prototype.txt")], check=True, env=child_env)
        installed_marker.write_text("installed", encoding="utf-8")
    visualization_packages = {"plotly": ("plotly>=6,<7", (6, 0)), "matplotlib": ("matplotlib>=3.9,<4", (3, 9))}
    missing = []
    for module, (requirement, minimum) in visualization_packages.items():
        if importlib.util.find_spec(module) is None:
            missing.append(requirement)
        elif tuple(int(v) for v in metadata.version(module).split(".")[:2]) < minimum:
            missing.append(requirement)
    if missing:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", *missing], check=True, env=child_env)
    importlib.invalidate_caches()
    sys.path.insert(0, str(PROJECT / "notebooks"))
    from colab_visuals import rows, table, dependency_graph, metrics_table, result_charts, runtime_chart
    from IPython.display import HTML, Markdown, display
    import matplotlib.pyplot as plt
    ORIGINAL = PROJECT / "study/results"
    EXPORTS = PROJECT / "notebook_exports"
    EXPORTS.mkdir(exist_ok=True)
    print("Study ready:", PROJECT)
    print("Embedded files:", __FILE_COUNT__, "| SHA-256 verified")
'''.replace('__DIGEST__', digest).replace('__PAYLOAD__', encoded).replace('__FILE_COUNT__', str(len(paths))), form=True)
markdown('''
    ## 2. Verify the original evidence

    This checks saved file hashes, predictions, metrics, 336 timing observations, the 36 saved
    Terraform validation reports, and the documented Checkov mismatch. It audits the original
    outputs; it does not contact AWS or execute Terraform/Checkov again.
''')
code('''
    audit = subprocess.run([sys.executable, str(PROJECT / "study/verify_evidence.py")],
                           cwd=PROJECT, capture_output=True, text=True, check=True, env=child_env)
    display(Markdown("```json\\n" + audit.stdout + "\\n```"))
    recorded_environment = json.loads((ORIGINAL / "environment.json").read_text())
    print("Original recording:", recorded_environment["time_utc"])
    print("Original machine:", recorded_environment["os"])
''')
markdown('''
    ## 3. Explore a configuration and its resource graph

    Start with `E05_a` and `E05_b`: the latter associates the subnet with a route table that has
    no default internet route, while another table still has one. Merely finding an internet
    gateway somewhere in the configuration is insufficient. `E11_a` illustrates an unresolved
    variable expression; `U01` is an uncertainty probe.

    **P1:** security group permits world-open TCP SSH. **P2:** an instance has an attached P1
    group, a public IPv4 assignment, and the correct default internet route. P2 is supported
    only by mode B. Hover over nodes and edge dots for details, or zoom using the graph toolbar.
    The graph is always built by mode B; the table compares both modes.
''')
code('''
    #@title Select a scenario, then run this cell again
    scenario = "E05_a" #@param __SCENARIOS__
    show_terraform = False #@param {type:"boolean"}
    show_json = False #@param {type:"boolean"}

    cases = {r["scenario"]: r for r in rows(PROJECT / "study/data/scenarios.csv")}
    case = cases[scenario]
    fixture = PROJECT / case["path"]
    display(Markdown("### " + scenario + " — " + case["description"]))
    print("Dataset split:", case["split"])
    payloads = {}
    for mode in ["A", "B"]:
        completed = subprocess.run([sys.executable, str(PROJECT / "study/detector.py"),
            str(fixture), "--mode", mode], cwd=PROJECT, text=True, capture_output=True, check=True, env=child_env)
        payloads[mode] = json.loads(completed.stdout)
    table([dict(mode=mode, **{k: row[k] for k in ["resource", "policy", "decision", "reason"]})
           for mode, payload in payloads.items() for row in payload["results"]])
    graph = dependency_graph(payloads["B"], scenario)
    display(HTML(graph.to_html(full_html=False, include_plotlyjs="cdn")))
    graph.write_html(str(EXPORTS / (scenario + "_graph.html")), include_plotlyjs=True)
    exposure = next(r for r in payloads["B"]["results"] if r["policy"] == "P2")
    table([{"condition": condition, "value": "unknown" if value is None else str(value)}
           for condition, value in exposure["evidence"]["predicates"].items()])
    if show_terraform:
        display(Markdown("```hcl\\n" + fixture.read_text() + "\\n```"))
    if show_json:
        display(Markdown("```json\\n" + json.dumps(payloads["B"], indent=2) + "\\n```"))
'''.replace('__SCENARIOS__', json.dumps(scenario_ids)), form=True)
markdown('''
    ## 4. Inspect the original recorded results

    The charts count **decisions**, not TP/FP/FN/TN categories. The table reports accuracy.
    An undetermined positive label counts as a false negative; an undetermined negative label
    does not count as a true negative. Unknown-label probes are excluded from accuracy metrics.
    For P2, mode A is unsupported and its precision is undefined.
''')
code('''
    recorded_summary = json.loads((ORIGINAL / "summary.json").read_text())
    metrics_table(recorded_summary)
    figure = result_charts(ORIGINAL, "Original recorded decisions — 25 October 2026")
    figure.savefig(EXPORTS / "original_decisions.png", dpi=180, bbox_inches="tight")
    plt.show()
    plt.close(figure)
    reference = rows(PROJECT / "study/reference_results/checkov_predictions.csv")
    mismatches = [r for r in reference if (r["decision"] == "positive") != (r["label"] == "1")]
    table(mismatches, ["scenario", "resource", "label", "decision"])
    display(Markdown("**Checkov reference:** 47/48 decisions agree with P1 labels. The mismatch concerns UDP port 22; P1 requires TCP SSH. This policy-definition difference does not establish superiority over Checkov."))
''')
markdown('''
    ## 5. Run a new experiment in this runtime

    This lightweight notebook runner imports the **unchanged detector and scoring function**.
    It first checks all 48 development assertions, then evaluates 24 cases in both modes and
    4 probes, and records 7 timed repetitions per mode/evaluation case (336 observations).
    The timing scope matches the original warm-process measurement: read, parse, checks,
    graph construction where enabled, and JSON serialization. Startup and imports are excluded.

    New outputs go into a unique directory. The notebook compares all 168 new decisions and
    reasons against the original outputs. It does not install or rerun Checkov/Terraform.
    Runtime measurements are descriptive and depend on the machine, load, and dependencies.
''')
code('''
    from datetime import datetime, timezone
    import uuid
    run_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:6]
    FRESH = PROJECT / "notebook_runs" / run_name
    completed = subprocess.run([sys.executable, str(PROJECT / "notebooks/colab_runner.py"),
        "--out", str(FRESH)], cwd=PROJECT, capture_output=True, text=True, check=True, env=child_env)
    display(Markdown("```json\\n" + completed.stdout + "\\n```"))
    fresh_summary = json.loads((FRESH / "summary.json").read_text())
    print("New run UTC:", json.loads((FRESH / "environment.json").read_text())["time_utc"])
    print("All original decisions reproduced:", fresh_summary["predictions_match_original"])
    metrics_table(fresh_summary)
    figure = result_charts(FRESH, "New notebook run — measured in this runtime")
    figure.savefig(EXPORTS / "fresh_decisions.png", dpi=180, bbox_inches="tight")
    plt.show()
    plt.close(figure)
    figure = runtime_chart(ORIGINAL, FRESH)
    figure.savefig(EXPORTS / "runtime_comparison.png", dpi=180, bbox_inches="tight")
    plt.show()
    plt.close(figure)
    table([{"run": name, "A median (ms)": round(s["runtime"]["A"]["median_ms"], 3),
            "B median (ms)": round(s["runtime"]["B"]["median_ms"], 3),
            "paired median B-A (ms)": round(s["runtime"]["paired_median_difference_ms"], 3)}
           for name, s in [("Original recorded", recorded_summary), ("New notebook", fresh_summary)]])
''')
markdown('''
    ## 6. Save the charts and your run

    The download contains the selected interactive graph as a standalone HTML file, PNG charts,
    and your new CSV/JSON results. Save the notebook to your Drive if you want to retain edited
    cells and outputs; runtime storage is temporary. The embedded snapshot contains the original
    evidence, so sharing this notebook also shares that study data.
''')
code('''
    #@title Package outputs (enable download when ready)
    download_zip = False #@param {type:"boolean"}
    export_zip = PROJECT / ("colab_results_" + run_name + ".zip")
    with zipfile.ZipFile(export_zip, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder, prefix in [(EXPORTS, "figures"), (FRESH, "new_run")]:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    archive.write(path, str(Path(prefix) / path.relative_to(folder)))
    print("Results archive:", export_zip)
    if download_zip:
        try:
            from google.colab import files
        except ImportError:
            print("Outside Colab: open the archive at the path above.")
        else:
            files.download(str(export_zip))
''', form=True)
markdown('''
    ## Interpretation and defense prompts

    - Explain why a world-open security group alone does not prove public instance exposure.
    - Compare `E05_a` and `E05_b` and point to the route-table association in the graph.
    - Explain why unresolved expressions remain undetermined and how they affect recall.
    - Distinguish added P2 coverage from improvements on the shared P1 policy.
    - Explain why a tiny paired synthetic corpus cannot establish production accuracy.

    P2 is potential configured IPv4 exposure under the protocol's assumptions, not proof of a
    successful SSH connection. The original report acknowledges Codex assistance. The notebook
    adds a display layer and a separate lightweight execution harness; it preserves the frozen
    detector and study inputs byte for byte.
''')

for index, cell in enumerate(cells):
    cell['id'] = f'rmt-{index:02d}'
    cell['metadata']['id'] = cell['id']
notebook = dict(cells=cells, nbformat=4, nbformat_minor=5,
    metadata={'colab': {'name': 'Cloud_Configuration_Experiment.ipynb', 'provenance': [],
                        'toc_visible': True},
              'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
              'language_info': {'name': 'python'},
              'rmt': {'study_commit': source_commit, 'bundle_sha256': digest,
                      'embedded_files': len(paths), 'saved_outputs': 'none'}})
target = ROOT / 'notebooks/Cloud_Configuration_Experiment.ipynb'
target.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'notebook': str(target), 'cells': len(cells), 'embedded_files': len(paths),
                  'bytes': target.stat().st_size, 'bundle_sha256': digest}))
