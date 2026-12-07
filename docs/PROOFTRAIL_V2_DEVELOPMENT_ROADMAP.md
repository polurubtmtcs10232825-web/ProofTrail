# ProofTrail 2.0 Phase 1 roadmap

Phase 1 is complete when the four audit documents exist and no application or evidence file has changed. Phase 2 now has a synthetic benchmark and protocol but remains partial because independent/external evaluation is pending. The next phase is **external-case preparation and isolated MLX feasibility**, not production deployment.

## Phase sequence

| Phase | Deliverables | Gate to proceed |
|---|---|---|
| 1. Technical audit (complete/partial) | baseline, hardware, missing-artifact, and dual-model preservation requirements | supervisor accepts limitations and no unsupported novelty claims |
| 2. Benchmark and evaluation protocol (partial) | 64 synthetic cases, separate answer keys, scorer, closeout, dual-model metrics, dataset-profile/incremental-analysis protocol | external-case selection, compatible deterministic run, and dependency remediation recorded |
| 3. Training dataset and MLX setup (completed/partial) | 1,152 authored synthetic examples, 960/192 scenario split, isolated MLX 0.32.2 environment, Qwen3 1.7B load and baseline, 20-step smoke adapter | environment/model/smoke gates pass; held-out structured validity improvement remains unresolved |
| 4. Domain fine-tuning (completed/partial) | 150-step ProofTrail-FM QLoRA adapter, checkpoints, matched held-out evaluation; Gemma 3 4B remains Model A | training completed, but adapted structured validity remained 0/8; no promotion or superiority claim |
| 5. VDEA reasoning engine (partial implementation) | shared model-independent adaptive retrieval, hypothesis/contradiction reasoning, verifier feedback, bounded trace | full benchmark-arm comparison and external review remain pending |
| 6. Advanced investigation platform (partial implementation) | provider envelopes, immutable comparison/selection records, deterministic profiling primitives; existing Streamlit/proof path preserved | full side-by-side UI, detailed report integration, and continuous processing remain pending |
| 7. External forensic case investigation | both models analyze permitted external evidence; source-bound verification, contradiction review and examiner selection | provenance, license, ground truth and realistic workflow independently reviewed |
| 8. Comparative research evaluation | matched-condition arms, ablations, independent review, accuracy where labels exist, grounding, replay, latency/memory/generalization | only then may superiority or contribution claims be considered |

## Phase 2 acceptance criteria

The baseline must record exact model identifier/digest, prompt, evidence snapshot digest, retrieval configuration, budget, raw output, parsed claims, verifier decision, proof digest and replay result. The scorer must distinguish retrieval errors, format errors, unsupported claims, incorrect citations, verifier refusals and appropriate abstentions. Existing negative results remain immutable reference rows.

## Dataset and training controls

Build schemas before examples. Each example should contain an objective, hypotheses, required/contradicting evidence predicates, allowed source roles, evidence locators, typed claim, verifier result, alternative/abstention label, and provenance. Apply scenario-, source-, entity-, template- and near-duplicate separation. Reserve final cases and hash manifests before model selection. Never place protected evidence or private adapters in the public release.

The training gate is conservative: no training on the application environment; no CUDA/BitsAndBytes assumption; no model-weight download before approval. Use MLX-LM in a future isolated environment, begin with Gemma 3 1B Instruct or another supported 1B–2B model, and test Gemma 3 4B only if quantized LoRA fits 16 GB unified memory with telemetry and headroom. Use structured-output SFT first; defer preference optimization.

## External forensic evaluation gate

Synthetic development results are insufficient for the ultimate objective. Before Phase 5 research claims, evaluate at least one permitted staged/public forensic scenario with source provenance, realistic formats, documented timestamps, ground truth or independently reviewed assertions, and replayable locators. The exposed 120-record OTRF compatibility case is development evidence, not a blind final test.

## Platform strategy

Keep Streamlit for the next implementation phase. Add investigator-facing evidence explorer, hypothesis/contradiction view, action trace, citation inspector, proof replay status, and comparison dashboard incrementally. Do not migrate frontend frameworks until a measured interaction or concurrency requirement exceeds Streamlit. Prioritize traceability and review over cosmetic redesign.

## Regression requirements

Run the existing test suite and `git diff --check`; preserve evidence hashes and security checks. Add regression tests for cross-case references, prompt-injection content, duplicate JSON keys, missing source roles, budget exhaustion, stale snapshots, contradictory observations, failed proof replay, re-signed locator tampering, and model unavailability. Every new VDEA claim must have a deterministic replay test or an explicit insufficient-evidence outcome.

## Stop conditions

Stop and report a blocker if private artifacts cannot be supplied, a dataset license is ambiguous, a model cannot fit with safe memory headroom, or the proposed system only improves abstention/format validity without improving verified forensic outcomes. Do not proceed to Phase 2 implementation until the supervisor accepts the baseline limitations and the evaluation protocol.
