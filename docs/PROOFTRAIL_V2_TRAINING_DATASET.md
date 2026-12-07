# ProofTrail-FM training dataset

The generated corpus is newly authored, synthetic, and separate from `benchmark/vdea_bench.py`. It contains 1,152 examples: 960 training examples from scenarios `fm-s001`–`fm-s020` and 192 validation examples from distinct scenarios `fm-s021`–`fm-s024`. There are 16 balanced task families with 72 examples each: relevance, interpretation, structured claims, temporal ordering, uncertainty, correlation, multi-hop, contradiction, alternatives, insufficiency, causation, missing evidence, citation, prompt injection, verifier feedback, and observation.

Outputs are stored locally under ignored `training_data/generated/prooftrail-fm-v1/` as full provenance JSONL plus MLX-native chat JSONL. Manifest digests are recorded in `manifest.json`. The generator and validator are `training/forensic_dataset.py`.

Validation command:

```text
.venv/bin/python -m training.forensic_dataset training_data/generated/prooftrail-fm-v1 --validate
.venv/bin/pytest -q tests/test_forensic_dataset.py
```

The corpus does not use VDEA benchmark answer keys, protected cases, public external datasets, or fabricated real-world evidence. The current examples are suitable for feasibility training only; their repeated synthetic construction and limited scenario diversity prevent claims of forensic generalization.
