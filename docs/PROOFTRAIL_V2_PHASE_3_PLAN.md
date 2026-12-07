# ProofTrail 2.0 Phase 3 plan: Mac-only MLX feasibility

Phase 3 is preparation and a small feasibility experiment. It must not modify the application environment, download weights before approval, or begin full research training.

## Isolated environment

Use a separate environment with a Python version supported by the selected MLX/MLX-LM release, preferably Python 3.11 or 3.12 rather than the application’s Python 3.14 until compatibility is verified. Install MLX-LM only in that environment after approval. The official MLX-LM documentation supports Gemma-family LoRA/QLoRA, prompt masking, validation JSONL, adapter checkpoints and configurable LoRA rank/scale/target keys: [LoRA guide](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md), [configuration](https://github.com/ml-explore/mlx-lm/blob/main/examples/lora_config.yaml).

## Candidate and smoke gate

Evaluate Qwen3 1.7B and Gemma 3 1B Instruct as candidates for Model B. Qwen3-1.7B is Apache-2.0 per its primary model card and Qwen documents MLX-LM support on Apple Silicon; Gemma 3 requires review of Google’s usage terms. Convert or obtain an MLX-compatible checkpoint only after approval. Use quantized LoRA only if the exact conversion is supported. Do not assume the existing Ollama GGUF is a training checkpoint. The first smoke run should use 8–16 non-sensitive examples, 2–4 validation examples, 256–512 maximum sequence length, prompt-masked structured-output SFT, seed 42, a small fixed iteration count, and LoRA rank 8. Record model/checkpoint digest, dataset digest, config, adapter digest, loss, changed tensors, wall time, peak unified memory, and thermal observations.

The smoke run passes only if the model loads, one optimizer update changes adapter weights, validation loss is finite, JSON output can be parsed, and peak memory leaves safe headroom for macOS. Abort on swap pressure, sustained thermal degradation, OOM, conversion mismatch, or malformed tokenizer/chat template behavior. Test 4B quantized LoRA only after 1B passes; with 16 GB unified memory it is conditional, not the default.

## Dataset preparation

Use approved synthetic/external examples with explicit objective, hypotheses, required evidence roles, supporting and contradictory locators, alternative support sets, missing-evidence labels, verifier outcomes, abstention rationale, and provenance. Split by scenario, template family, source, and entity. Hash manifests before training. Keep final held-out cases examiner-controlled and separate from adapters/logs.

## Evaluation

Compare unchanged 1B against the adapted 1B using identical prompts, evidence packets, decoding, context, quantization, and resource budgets. Report structured validity, evidence selection precision/recall/F1, claim resolution, citation precision/recall, unsupported claim rate, appropriate abstention, verifier/replay success, latency, peak memory and tokens. Do not promote an adapter for lower loss alone. Keep VDEA implementation and training effects isolated in separate arms.

## Stop conditions

Stop if the checkpoint cannot be legally/technically obtained, MLX conversion is unsupported, memory headroom is unsafe, or gains are limited to formatting/default abstention. No preference optimization, full fine-tuning, CUDA stack, or production model replacement belongs in this phase.
