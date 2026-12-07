# ProofTrail 2.0 dual-model forensic architecture

## Scope and non-claims

Model A remains the existing local `gemma3:4b`. Model B will eventually be called **ProofTrail-FM**, but that name must not imply an existing trained model: no ProofTrail-FM weights or adapter currently exist. Dual-model use is a product/comparison capability, not novelty by itself. The primary algorithmic contribution remains shared verifier-directed evidence acquisition.

## Model-independent boundary

Both models must consume the same immutable case snapshot, objective, evidence packet, retrieval budget, context limit, call limit, timeout, and deterministic verification interface. A provider adapter may translate chat templates and parse a model-specific response, but it may not alter case scope, evidence bytes, source locators, verifier rules, or replay inputs.

```text
registered evidence -> immutable snapshot -> shared retrieval/VDEA boundary
                                      -> Model A adapter -> validated output --+
                                      -> Model B adapter -> validated output --+-> shared verifier
                                                                                -> proof/replay/report
```

The standardized output envelope should contain model identity/digest, prompt/config digest, objective digest, snapshot digest, raw output reference, structured observations, hypotheses, claims, citations, contradictions, missing evidence, abstentions, validation errors, resource telemetry, and verifier results. Raw model output and normalized output remain separate.

## Investigator comparison modes

1. Model A only.
2. ProofTrail-FM only.
3. Independent comparison: both receive the same snapshot/objective and never see the other output.

Comparison stores agreement/disagreement at claim level, supporting/contradictory references, verification status, replay status, latency, calls, token counts where observable, and peak memory where measurable. An examiner may select a model analysis, individual findings, or a combined reviewed report and add notes. Selection cannot upgrade an unsupported claim: only the shared verifier and replay path can produce a verified finding, and provenance remains attached to the source model.

## Candidate policy

Qwen3-1.7B is a strong candidate for Model B because the primary model card identifies Apache-2.0 licensing and the Qwen project documents Apple Silicon MLX-LM support. Gemma 3 1B Instruct is a credible alternative and has an MLX community QAT 4-bit representation, but Google’s Gemma terms must be reviewed before redistribution or training. Qwen3-0.6B is a fallback only if 1.7B and Gemma 1B fail memory/latency gates. The decision must use matched structured-output, grounding, replay, latency and memory measurements—not parameter count.

## Preservation matrix

| Existing capability | Model A | Model B | Comparison requirement |
|---|---|---|---|
| Vault, hashes, custody | shared | shared | identical snapshot digest |
| Ingestion/normalization/provenance | shared | shared | same parser and locators |
| Keyword/semantic retrieval | shared | shared | same evidence budget |
| Graph and temporal leads | shared | shared | model sees bounded derived context |
| Structured claims | adapter-normalized | adapter-normalized | one schema |
| Deterministic verification | shared | shared | same reason codes |
| Proof generation/replay | shared | shared | no model-specific bypass |
| Reports/PDF/case management | shared | shared | model provenance retained |
| Examiner selection | shared UI/workflow | shared UI/workflow | selection is review, not verification |

Sequential execution is the default on 16 GB unified memory: load Model A, persist its output, release resources, then run Model B against the same snapshot. Simultaneous residency requires a later measured experiment. Cancellation, memory-pressure handling, checkpoints, and restart-safe report assembly are mandatory.
