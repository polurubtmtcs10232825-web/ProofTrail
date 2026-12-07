# ProofTrail-FM model evaluation

Evaluation used eight predeclared examples from validation scenarios `fm-s021`–`fm-s024`, separate from training scenarios. Prompt, `/no_think` control, output envelope, greedy sampling, seed 42, max generation 180 tokens, and model checkpoint were held constant.

| Arm | Valid envelopes | Cases | Mean latency | Result |
|---|---:|---:|---:|---|
| Qwen3-1.7B unchanged | 0 | 8 | 7.461 s | runtime success, schema drift |
| 20-step smoke adapter | 0 | 8 | 7.610 s | no structured-output improvement |
| 150-step ProofTrail-FM adapter | 0 | 8 | 7.825 s | no structured-output improvement |

The base and adapted outputs frequently produced prose, Markdown fences, scalar strings instead of typed arrays, or incomplete envelopes. No claim-resolution or citation score is reported because invalid envelopes cannot be fairly scored as structured claims. This is a negative feasibility result, not evidence that the model has no forensic capability.

The existing Gemma 3 4B four-case result remains a separate preliminary experiment and is not pooled with this eight-case Qwen evaluation. No direct Gemma comparison was run in this phase.

## Deployment status

The adapter runs through MLX-LM with `--adapter-path training_runs/prooftrail-fm-v1/full-adapter`. It is not converted to Ollama, not integrated into the application, and not suitable for examiner-facing use. A future deployment smoke test must preserve model/checkpoint/adapter digests, runtime versions, prompt configuration, and source-bound verification.
