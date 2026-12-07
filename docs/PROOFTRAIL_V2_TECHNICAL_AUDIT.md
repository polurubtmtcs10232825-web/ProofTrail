# ProofTrail 2.0 technical audit

**Scope.** Phase 1 only. This document audits the checkout at commit `2f130bc` on branch `prooftrail-v2-research`; it does not change application code, datasets, model environments, or protected benchmarks.

## Verdict and environment

Overall verdict: **PARTIAL**. The v1 baseline has strong evidence-integrity and replay controls and a substantial local investigation workflow. It does not yet establish AI superiority, general forensic reasoning, or independently reproducible fine-tuning.

Observed on 2026-12-07:

| Item | Observation | Consequence |
|---|---|---|
| Computer | MacBook Air, Apple M4, 10 cores (4 performance/6 efficiency), arm64 | Apple Silicon; CUDA-only training code cannot run |
| Memory | 16 GB unified memory | 4B training is high-risk; leave headroom for macOS and Ollama |
| Storage | 228 GiB volume, 97 GiB available | Enough for one small model/adapter experiment, not many full checkpoints |
| OS/Python | macOS 27.2.1; Python 3.14.5 | Existing environment is not a safe MLX training environment |
| Local services | Ollama installed; daemon was not reachable during audit | Installed tag/model state could not be independently enumerated |
| ML stack | `mlx`, `mlx_lm`, PyTorch, Transformers, PEFT, BitsAndBytes absent in `python3` | No training was attempted or installed |

The hardware inspection did not retain device serials or user data. The request's stated ~97 GiB free space is confirmed.

## Repository inventory

Available public areas include `ai_assistant/`, `benchmark/`, `datasets/`, `graphs/`, `ingestors/`, `reports/`, `training/`, `vault/`, `verify/`, `tests/`, and the research documentation under `docs/`. Synthetic release cases and development fixtures are present. `docs/RESEARCH_EXPERIMENT_INVENTORY.json` records prior experiments.

Not present in the checkout, or not safely inspectable for this audit: private adapter weights, merged model exports, reserved GraphBench recipes/questions/review sheets, held-out final inputs, private run metadata, and the full external-evidence text. The public documentation explicitly says these remain private (`docs/REPRODUCIBILITY.md`). No reserved data was materialized.

## Architecture observed

Registration and custody are implemented in `vault/registration.py`, `vault/evidence_vault.py`, `vault/custody.py`, and `vault/blockchain_ledger.py`. Ingestion and byte/record locators are in `ingestors/native.py`, `ingestors/event_store.py`, and `ingestors/csv_ingestors.py`. Case scope is enforced by `case_registry.py` and event storage.

The assistant in `ai_assistant/investigator.py` performs question planning, bounded lexical/identifier retrieval, optional semantic retrieval, neighboring-record expansion, deterministic pattern discovery, conflict collection, bounded packet calls, structured parsing, citation checks, and claim translation. `ai_assistant/semantic_index.py` supplies optional multilingual embeddings. `ai_assistant/assistant.py` is the earlier simpler workflow.

Verification is explicit and typed (`verify/typed_claims.py`, `verify/claim_verifier.py`). Graph construction is used for relationships and claim composition (`graphs/relationship_graph.py`, `reports/compositional.py`). Replayable proofs are produced by `reports/proof_engine.py`, `reports/bound_proof.py`, and `replay_bundle.py`. Reports include only approved/replayed findings through `reports/gated_report.py`.

## Capability classification

| Capability | Classification | Evidence and limitation |
|---|---|---|
| Evidence retrieval | Implemented and validated | `ai_assistant/investigator.py:search`; development comparisons exist, but only small synthetic scopes |
| Semantic ranking | Implemented but incompletely validated | `semantic_index.py`; `RESEARCH_EXPERIMENT_INVENTORY.json` reports fusion recall 1.0 but no gain over hybrid and higher latency/RSS |
| Source-aware retrieval | Implemented and validated | source counts, required profiles, packet grouping in `investigator.py` |
| Entity resolution | Partially implemented | identifier/underlying-record grouping exists; no independently scored entity-resolution benchmark |
| Temporal graph construction | Implemented but incompletely validated | temporal claims and ordering in `typed_claims.py`/`compositional.py`; planner probe was small and negative |
| Multi-hop graph traversal | Partially implemented | `patterns.transfer_paths` and compositional graph exist; not a general learned traversal system |
| Multi-source correlation | Implemented but incompletely validated | deterministic patterns and composite claims; external/general validation absent |
| Structured claim generation | Implemented and validated in development | schemas/translation in `investigator.py`; invalid/uncited claims are rejected |
| Temporal uncertainty | Implemented but incompletely validated | timestamp parsing and skew bounds exist; uncertainty is not comprehensively calibrated |
| Contradiction detection | Implemented but incompletely validated | peer conflict collection and typed verifier support; no broad contradiction metric |
| Alternative hypotheses | Absent as a first-class capability | leads/questions exist, but no competing-hypothesis state or scored alternatives |
| Evidence-gap identification | Partially implemented | missing requested profiles and limitations are surfaced; no gap-directed retrieval policy |
| Iterative evidence retrieval | Implemented experimentally, not validated | `graph_planner.py` loops up to three calls; inventory records zero correct iterative replays in a two-question probe |
| Adaptive evidence selection | Partially implemented | history seeds and semantic/lexical boosts exist; selection is not verifier-directed |
| Verification feedback | Partially implemented | claims are verified after model output; planner does not use verifier failure to formulate a new evidence request |
| Claim refinement | Partially implemented | repair is schema/citation repair, not semantic refinement preserving the original proposition |
| Counterfactual reasoning | Absent | no counterfactual claim type or controlled intervention evaluation |
| Appropriate abstention | Implemented but incompletely validated | refusal/empty outputs and insufficient evidence are represented; calibration/generalization unmeasured |
| Citation grounding | Implemented and validated for provenance mechanics | citation references must be in scope; citation correctness remains model/data dependent |
| Prompt-injection resistance | Implemented but incompletely validated | untrusted evidence handling and tests in `tests/test_gated_investigation.py`; heuristic, not adversarially complete |
| Source-bound proof generation | Implemented and validated in development | `reports/bound_proof.py`, `reports/compositional.py`, replay tests |
| Independent proof replay | Implemented and validated in development | `replay_bundle.py`, `tests/test_verification_replay.py`; authenticity/completeness are not established by replay |
| Investigation completeness | Partially implemented | coverage counters and missing profiles exist; no accepted completeness criterion |
| Model comparison | Implemented but incompletely validated | benchmark scripts and historical comparisons; small author-reviewed sets and no independent expert validation |
| Resource-budget enforcement | Implemented and validated in code | call/time/packet/context limits in `ExaminationLimits` and `graph_planner.py`; effectiveness needs stress tests |

## Strengths and weaknesses

The strongest contribution is the separation between untrusted model interpretation and deterministic, case-bound verification, with byte-preserving provenance and independently replayable proof bundles. The system also records negative/insufficient outcomes instead of forcing a conclusion.

The principal weakness is an intelligence bottleneck: retrieval, model packet interpretation, and deterministic verification are mostly a linear pipeline. The verifier rejects or accepts candidate propositions but does not reliably drive new evidence discovery. Graph planning is a bounded experimental loop over examiner-approved claims, not autonomous hypothesis investigation. The model can omit relevant observations, misstate chronology, or produce incomplete summaries; citations alone do not prove the narrative.

Historical results must remain separated: retrieval F1 was 56.60% keyword, 60.78% checkpoint Gemma, 58.82% bounded Gemma; the nine-question author-reviewed F1 was 57.14% AI-only versus 80% deterministic and combined; constrained selection F1 was 0.000 base, 0.333 authored, 0.338 teacher-assisted. None supports superiority.

## Reproducibility and security limits

`docs/REPRODUCIBILITY.md`, `docs/EXTERNAL_DATASETS.md`, and `docs/SECURITY_AND_LIMITATIONS.md` correctly document that independent expert validation is pending, private artifacts are withheld, and replay attests to declared bytes/propositions rather than authenticity, completeness, identity, causation, or intent. The production model is the original local `gemma3:4b`; no fine-tuned adapter is integrated.

The audit therefore recommends preserving v1 as a frozen baseline and publishing future runs with dataset manifests, exact prompts, model digests, seeds, resource telemetry, raw structured outputs, verifier decisions, and proof-replay results.
