# Analysis decisions after the frozen evaluation

The raw Checkov comparison found one disagreement: E02_b, aws_security_group.main. The fixture permits UDP port 22 from 0.0.0.0/0; P1 explicitly concerns TCP SSH (or all protocols). Checkov 3.3.30 CKV_AWS_24 reports failure. Inspection of its installed AbsSecurityGroupUnrestrictedIngress.contains_violation implementation confirmed that the port-interval branch does not require TCP.

This is a semantic mapping limitation, not evidence that Checkov is defective or that the prototype outperforms it. The anticipated full policy equivalence in the protocol was not realized. The original checkov_predictions.csv and checkov_metrics.json preserve the comparison against all 48 authored P1 labels, including the one nominal false positive under those labels. Those metrics are not suitable for ranking the tools because their objectives differ on UDP. No fixture, label, detector rule, or original output was changed.

The report therefore gives 47/48 raw label agreement, 22 Checkov alerts and 26 passes, explains the UDP disagreement, and omits Checkov from the matched-policy metric table. This is transparent post-evaluation interpretation, not removal of an unfavorable case from the experiment.

The P2 unknown cases E11 and E12 were anticipated by the protocol and remain in all 24-case primary denominators. Two undecided positives count as false negatives; two undecided negatives do not count as true negatives. The four probes are excluded because their reference P2 labels are unknown, not because of detector performance.
