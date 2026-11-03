# Assignment 4 empirical pilot protocol

Research topic: Research on Methods for Identifying Cloud Infrastructure Vulnerabilities Based on Configuration Analysis.

This protocol is specified before running the evaluation. It is a small local pilot of Assignment 3, not the full diploma evaluation. The corpus is constructed, not sampled from production. All configurations and reference labels are authored with AI assistance in the same workflow as the detector. Labels are specified in the scenario matrix before scanning; this does not constitute independent or blinded labeling.

## Question and hypotheses

On a constructed set of small AWS Terraform configurations, how does adding explicit resource relationships change coverage of potential direct IPv4 SSH exposure, shared-policy accuracy, and analysis time?

H1: Mode B will identify more labeled instance exposure violations than attribute-only mode A. This tests coverage gained by adding a policy; it does not prove that graph data structures are superior to other implementations.

H2: Adding the relationship policy will leave predictions for the shared security-group policy unchanged. Runtime differences are exploratory and have no prespecified acceptable threshold.

## Policies and assumptions

P1 (SG_OPEN_SSH): An aws_security_group has an inline ingress rule with literal 0.0.0.0/0, TCP (tcp or 6) with a port interval containing 22, or all protocols (-1). This is a security-group rule violation regardless of whether the group is attached or the subnet is public.

P2 (INSTANCE_PUBLIC_SSH): An aws_instance has a referenced security group satisfying P1, an explicitly enabled public IPv4 assignment (or an omitted instance setting with subnet map_public_ip_on_launch=true), and an explicit subnet association to a route table with 0.0.0.0/0 targeting an internet gateway attached to the same VPC. This is configuration-inferred potential exposure under stated assumptions, not an observed successful SSH connection.

Assumptions: complete self-contained resource inventory, default allowing network ACL, no host firewall or service reachability claim, one primary interface, no EIP, no competing routes, IPv4 only. A false P2 means that this precise conjunction is absent, not that the infrastructure is generally secure. Narrower internet routes and split-CIDR encodings are outside this pilot. The public-address setting describes intended assignment, not a measured allocated address. AMI IDs are inert example literals; there is no deployment.

Modes share a parser and P1 logic. A assesses P1 and explicitly returns unsupported for P2. B additionally builds a directed resource-reference graph and assesses P2. Missing inputs and expressions not resolved by the prototype return undetermined; a known false conjunct can still establish a negative P2 label. Python-hcl2 parses syntax but the prototype is not a complete Terraform evaluator.

## Dataset and split

Four development families with two variants each (8 cases), twelve evaluation families with two variants each (24 cases), and four separate uncertainty probes (4 cases): 36 configurations. Each configuration has two security groups and one target instance. Evaluation has 48 P1 and 24 P2 assessment units. Paired variants stay in the same split. Families share a generator and a base topology, so this is only a development/evaluation separation within a constructed corpus, not evidence of generalization to independent projects.

Labels and their rationales are recorded separately in labels.csv and scenarios.csv before scanning. The scenario generator never imports the detector. Each evaluation family has one P2-positive and one P2-negative case. E11 and E12 use fully specified Terraform expressions (variable defaults and local references) that make reference labels definite but exceed the prototype expression resolver. Keep these in the primary evaluation; do not remove them to improve scores. Probe P2 labels are genuinely unknown because external values are unspecified and are excluded from primary metrics.

## Measurement

Assessment unit: scenario, target resource, policy. Record TP, FP, FN, TN, positive/negative/undetermined/unsupported decisions, and decided coverage. On a reference-positive unit, every absent positive prediction counts as FN, including unsupported and undetermined results. An undecided reference-negative unit is not TN. Precision=TP/(TP+FP); recall=TP/(TP+FN); F1=2TP/(2TP+FP+FN); an undefined ratio is N/A. Report shared P1 separately from added P2 and from the pooled target-policy total.

Checkov is a reference only for its semantically comparable IPv4 SSH security-group rule CKV_AWS_24. Run a fixed installed version with that built-in check, disabled external downloads, and preserve raw JSON and stderr. Do not score unrelated alerts as false positives. No equivalent Checkov P2 mapping is selected for this pilot; no claim is made that Checkov lacks graph policies. Checkov runtime is not compared with the in-process prototype.

Freeze hashes of detector, generator, labels, scenario files, and this protocol after checking development cases and before the first evaluation. Save any subsequent change and reason. No tuning based on evaluation outcomes. Validate Terraform syntax/schema locally if a CLI and provider can be installed; validation is not the security label oracle. Do not provision cloud infrastructure.

Time file reading, HCL parsing, policy evaluation, optional graph construction, and JSON serialization in one process. Exclude interpreter startup, package imports, and disk writing of results. Run one untimed warm-up per mode and case, then seven measured paired repetitions per evaluation case with alternating A/B order. Report median per scenario, then median and IQR across the 24 scenario medians, plus the median paired difference. Measurements are warm-cache local observations, not deployment/CI latency or production scaling estimates. Repeated timings are not independent security observations. Preserve every measured value.

## Interpretation and limitations

Use descriptive results; do not claim statistical significance from a small, paired, correlated synthetic corpus. Discuss false negatives, abstentions, expression limitations, the deterministic labels, shared authorship, constrained AWS scope, and lack of live reachability validation. A perfect subset result would show conformance to these fixtures only. Report all unfavorable and inconclusive outcomes. The student must review, rerun, understand, and accurately acknowledge the AI-assisted implementation before defense.
