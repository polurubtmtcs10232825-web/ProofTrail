# ProofTrail-VDEA benchmark

`benchmark/vdea_bench.py` defines schema `prooftrail.vdea.case.v1` and answer schema `prooftrail.vdea.answer.v1`. The pilot contains 64 questions across 16 synthetic scenario families: single-source, multi-source, two-hop, multi-hop, temporal sequence, temporal uncertainty, missing evidence, contradiction, alternative hypothesis, ambiguous entity, duplicate observation, unsupported causation, citation grounding, prompt injection, distractor, and integrity/replay.

Each case includes scenario/partition identifiers, source types, acquisition references, question, evidence roles, deterministic ground-truth provenance, scoring policy, and explicit resource budget. The separate answer key contains verdict, required roles, support, contradiction, alternatives, missing evidence, uncertainty, and complexity.

The generator uses no protected cases, external downloads, model calls, or private evidence. It emits 16 scenarios × 4 questions: one each of VERIFIED, REFUTED, INSUFFICIENT, and AMBIGUOUS. The pilot intentionally includes cases where ordinary retrieval should suffice and cases where more retrieval cannot resolve the question.

This is a development benchmark, not independent validation. Synthetic evidence is labelled synthetic and must not be described as live criminal-investigation evidence.
