# Development record

The first development-only run detected a packaging conflict: Checkov's bc-python-hcl2 distribution and python-hcl2 both install the hcl2 import namespace, but expose different parsed value shapes. No evaluation results had been generated. The prototype parser was moved to its own dependency directory (.deps/prototype), ahead of the shared package directory only in prototype processes. Checkov runs in a separate process with .deps as its PYTHONPATH. Development checks were rerun before freezing evaluation artifacts.

Terraform fmt was applied before the evaluation freeze. This changes whitespace only. The generator produces equivalent unformatted HCL; rerunning it requires a new freeze because file hashes change.

The current python-hcl2 8.1.4 API preserves quotes by default. Development checks also exposed that output-shape change. The prototype now explicitly requests SerializationOptions(strip_string_quotes=True). All 48 development assertions passed after these two dependency/API fixes, before any evaluation run.
