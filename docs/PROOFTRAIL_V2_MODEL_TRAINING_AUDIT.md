# ProofTrail 2.0 model-training audit

## Confirmed status

The repository contains an executable, CUDA-dependent QLoRA pipeline, not local trained weights. `training/qlora.py` pins `google/gemma-3-4b-it` at revision `093f9f388b31de276ce2de164bdc2081324b9767`, requires CUDA, uses 4-bit NF4 double quantization, assistant-token-only loss, batch size 1, gradient accumulation 8, seed 42, and LoRA rank 8/alpha 16 on language-model `q_proj` and `v_proj`. Default learning rate is 2e-4; balanced mode uses 1e-4, three warmup steps, linear scheduling and planned exposure logging. Maximum encoded sequence length is 1024 in `training/objective.py`.

`training/evaluate.py`, `training/evaluate_expanded.py`, `training/audit_smoke.py`, and `training/merge.py` demonstrate intended execution and validation. `training/merge.py` refuses an adapter without changed-tensor evidence and records base revision/adapter hash in merged-model provenance.

The historical inventory reports two 54-step runs (authored and teacher-assisted), but their adapter files and run metadata are not present in this public checkout. The production application remains the base Ollama Gemma tag. No adapter or merged model was found locally under the repository. This is **documented historical training**, not independently rerunnable training from this checkout.

## Data, objective, and results

The task is narrow structured selection/confirmation, not general forensic reasoning. Examples are paired authored/teacher JSONL records with a validation split; the training code hashes inputs and validates the pair. `constraint.py` can force a finite JSON grammar for candidate claims. The objective masks prompt tokens and trains only assistant tokens.

The documented 66-example constrained evaluation reported selection F1: base 0.000, authored 0.333, teacher-assisted 0.338. Plain protocol validity/hits were base 0/0, authored 58 valid/9 hits, teacher 54 valid/11 hits; finite protocol validity was 66 for all, with hits 0/10/12. The repository itself labels the result negative: formatting validity did not establish broad factual selection and neither adapter was promoted.

The zero base score is therefore not safely attributable to reasoning failure. Directly supported possibilities are protocol sensitivity and parser/format validity: the plain base arm had zero valid outputs while finite grammar made all 66 valid but still produced zero hits. Other hypotheses—prompt mismatch, task-definition mismatch, conversion differences, or weak evidence selection—require the missing run outputs and exact private data. They must be tested with raw-output validity, semantic claim accuracy, citation accuracy, and verifier outcomes reported separately.

## Mac feasibility

The current QLoRA stack cannot run on this M4 because it explicitly checks `torch.cuda.is_available()` and uses `torch.cuda.*`; BitsAndBytes is not installed and is not an Apple GPU backend. Do not alter the existing environment.

For a future isolated environment, MLX-LM is the conservative choice. Its official LoRA guide documents LoRA and quantized LoRA, Gemma support, prompt masking, validation, and local JSONL data; the official configuration exposes rank, scale, target keys, sequence length, gradient accumulation, and checkpointing ([MLX-LM LoRA documentation](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md), [configuration](https://github.com/ml-explore/mlx-lm/blob/main/examples/lora_config.yaml)). The repository contains Gemma 3 model support ([implementation](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/models/gemma3.py)), but the exact checkpoint conversion and text-only Gemma 3 4B path must be smoke-tested before commitment.

With 16 GB unified memory, start with Gemma 3 1B Instruct or another supported 1B–2B text model. Gemma 3 4B quantized LoRA is a conditional experiment only after a 32-token forward pass, a 256-token one-step update, and peak-memory telemetry succeed with at least 4 GB headroom. Full fine-tuning and preference optimization are out of scope on this Mac. Structured-output SFT is preferable to preference optimization because the research question concerns grounded propositions and abstention, not conversational preference.

## Future training gate

Create a separate Python/MLX environment outside the application. First train on 8–16 non-sensitive smoke examples with train/validation/test separation, prompt masking, deterministic seed, and adapter hash. Then run an untouched development slice and a reserved test slice. Promote only if structured validity, claim-level F1, citation precision, unsupported-conclusion rate, appropriate abstention, and replay success all improve over the base under paired conditions. A lower loss alone is not a promotion criterion.

Recommended candidate order: Gemma 3 1B Instruct for the first smoke experiment; Gemma 3 4B only if memory and latency gates pass; a second small supported model only as a controlled comparison. Keep the original Ollama model as the deployment baseline and do not silently replace it.
