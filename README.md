# AWS Terraform network configuration analysis

Python prototype and empirical pilot for **Research on Methods for Identifying Cloud Infrastructure Vulnerabilities Based on Configuration Analysis**, Research Methods and Tools, Assignment 4, Astana IT University.

**Authors:** Dias Tleumurat (242048) and Serik Abay (242627), group CS-2407.

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/DiasTleumurat/aws_terraform_network_configuration/blob/main/notebooks/Cloud_Configuration_Experiment.ipynb)

The prototype reads Terraform HCL using `python-hcl2`, extracts AWS resources, and uses NetworkX to analyze resource references. Mode A checks security-group attributes. Mode B adds a graph-based check for potential public IPv4 SSH exposure. The study uses 36 constructed configurations: 8 development cases, 24 evaluation cases, and 4 uncertainty probes.

## Run in Google Colab with graphs

Open the notebook using the button above and choose **Runtime → Run all**. A CPU runtime is sufficient. Section 3 has a scenario selector: try `E05_a`, then `E05_b`, and rerun that cell to see why the route-table association changes the result.

The notebook shows an interactive AWS resource graph, per-resource decisions, policy coverage charts, accuracy tables, and original versus new runtime measurements. It reruns the prototype with 48 development checks and 336 timing observations, compares all 168 decisions against the original evidence, and exports charts plus fresh results. Saved Terraform/Checkov evidence is audited but those tools are not rerun.

Because this repository is private, Colab may require GitHub access to open the link. Alternatively, download [Cloud_Configuration_Experiment.ipynb](notebooks/Cloud_Configuration_Experiment.ipynb) and use **File → Upload notebook** in [Colab](https://colab.research.google.com/). The notebook embeds the study snapshot, so its execution needs no GitHub token or repository clone. [Colab supports notebook uploads](https://research.google.com/colaboratory/faq.html).

Notebook source and helpers are in `notebooks/`. Rebuild the embedded snapshot with `python notebooks/build_notebook.py`. The original study code and its 43 frozen hashes remain unchanged; the notebook uses a separate lightweight runner for fresh measurements.

## Code and evidence

| Path | Contents |
| --- | --- |
| [study/detector.py](study/detector.py) | HCL loading, resource extraction, dependency graph, and policy checks |
| [study/run_study.py](study/run_study.py) | Development checks, frozen inputs, timed evaluation, and metrics |
| [study/data/](study/data/) | Terraform fixtures, scenario descriptions, and reference labels |
| [study/PROTOCOL.md](study/PROTOCOL.md) | Study design, policy definitions, assumptions, and scoring rules |
| [study/results/](study/results/) | Original predictions, raw JSON outputs, timings, and SHA-256 hashes |
| [study/reference_results/](study/reference_results/) | Terraform validation and Checkov reference outputs |
| [study/verify_evidence.py](study/verify_evidence.py) | Audit of the saved evidence and input hashes |
| [Report PDF](output/Assignment_4_Abay_Serik_Dias_Tleumurat.pdf) | Four-page report with both authors |
| [report/](report/) | Editable LaTeX source, tables, and figure |
| [Overleaf package](output/Assignment_4_Overleaf.zip) | Source package for importing into the existing project |
| [Evidence archive](output/Assignment_4_Evidence.zip) | Standalone submission package |
| [DEFENSE_GUIDE_EN.txt](DEFENSE_GUIDE_EN.txt) | Oral-defense outline and demonstration examples |

## Run the analyzer

Use Python 3.12; the recorded run used Python 3.12.14. Run commands from the repository root.

```sh
git clone https://github.com/DiasTleumurat/aws_terraform_network_configuration.git
cd aws_terraform_network_configuration
python -m pip install --target .deps/prototype -r study/requirements-prototype.txt
python study/detector.py study/data/evaluation/E05_b/main.tf --mode B
python study/detector.py study/data/evaluation/E05_b/main.tf --mode A
```

The output is JSON with resource-level decisions and reasons. These commands read local configuration files; they do not deploy infrastructure or require AWS credentials. On the original Windows laptop, `run_demo.ps1` also locates the bundled Python runtime automatically.

## Reproduce and audit

Audit the original evidence with Python's standard library:

```sh
python study/verify_evidence.py
```

To repeat the complete prototype experiment, install the reference and plotting packages as well: the runner records their versions. Keep the prototype parser in its separate directory because Checkov uses a different distribution with the same `hcl2` import name.

```sh
python -m pip install --target .deps -r study/requirements-reference.txt -r study/requirements-figures.txt
python study/run_study.py --out study/rerun_1
```

Choose a new output directory for each run. The runner refuses to overwrite a completed run. Original results stay in `study/results/`; timings will vary between runs and computers. Exact recorded reference dependencies are listed in `study/checkov_environment.lock.txt`. Terraform and Checkov reproduction steps are in [START_HERE.txt](START_HERE.txt).

The frozen manifest covers the original code, protocol, fixtures, and labels. Changing them invalidates the original evidence audit. Git preserves their bytes across platforms through `.gitattributes`.

## Recorded results

The original run was recorded on 25 October 2026.

| Measure | Result |
| --- | --- |
| Terraform validation | 36/36 valid, no errors or warnings |
| Development assertions | 48 passed |
| Shared security-group policy P1, modes A and B | 21 TP, 0 FP, 0 FN, 27 TN |
| Exposure policy P2, mode B | 10 TP, 0 FP, 2 FN, 10 TN; 4 undetermined decisions |
| P2 recall / F1 / decided coverage, mode B | 83.3% / 90.9% / 83.3% |
| Checkov CKV_AWS_24 agreement with P1 labels | 47/48 |
| Median runtime across scenario medians, A / B | 9.459 ms / 9.800 ms |
| Raw timing observations | 336 |

For P2, two undetermined positive cases count as false negatives; two undetermined negative cases do not count as true negatives. Mode A marks P2 unsupported. The Checkov disagreement concerns UDP port 22 versus this study's TCP SSH definition; it is not evidence of superiority over Checkov. See [ANALYSIS_NOTES.md](study/ANALYSIS_NOTES.md).

These fixtures are synthetic and correlated. P2 describes potential configured exposure under the protocol's assumptions, not a verified network connection. The pilot does not establish performance on real production repositories. The report acknowledges Codex assistance with implementation, execution, analysis, and drafting.
