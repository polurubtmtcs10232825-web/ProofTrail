# ProofTrail-FM MLX training record

## Environment

Training used a separate ignored `.mlx-venv` on arm64 macOS with Python 3.14.5, MLX 0.32.5, MLX-LM 0.32.2, Transformers 5.26.0, and Metal. The first sandboxed import reported no Metal device; an elevated local execution confirmed `metal_available=True` and `Device(gpu, 0)`.

Qwen3-1.7B was downloaded from the official Hugging Face model repository and loaded successfully. The model card identifies Apache-2.0 licensing. The original Ollama Gemma 3 4B model was preserved and not modified.

## Runs

Smoke: 4 LoRA layers, rank 8, batch 1, max sequence 512, prompt masking, gradient checkpointing, 20 iterations. Validation loss was 4.945 initially, 3.384 at iteration 10, and 1.417 at iteration 20. Adapter SHA-256: `9ac3080f1956d1649f66fc9cf4eeccefc79e105bc6f5b8bf74ce270f21cead09`.

Bounded run: same configuration for 150 iterations. Validation loss reached 0.057 at iteration 150; checkpoints were saved at 50, 100, and 150. Final adapter SHA-256: `640c1d4decfcd88f2c61bb6d1a1234bbde6b7de3da824ff1763286243bb47793`. The adapter is loadable through MLX-LM and is a research artifact, not a production model.

Repeated warnings reported 560-token examples truncated to the 512-token limit. This is a data/sequence limitation and must be corrected or explicitly controlled in a future run.

## Reproduction

```text
.mlx-venv/bin/mlx_lm.lora --model Qwen/Qwen3-1.7B --train \
  --data training_data/generated/prooftrail-fm-v1/mlx \
  --fine-tune-type lora --num-layers 4 --batch-size 1 --iters 150 \
  --val-batches 16 --steps-per-report 10 --steps-per-eval 25 \
  --grad-checkpoint --max-seq-length 512 --mask-prompt \
  --adapter-path training_runs/prooftrail-fm-v1/full-adapter \
  --save-every 50 --seed 42
```

## Interpretation

Loss reduction demonstrates optimization, not domain adaptation. On the same eight held-out validation examples, unchanged Qwen3-1.7B, the 20-step adapter, and the 150-step adapter each produced 0/8 valid standardized envelopes. Mean generation latency was 7.461s, 7.610s, and 7.825s respectively. The fine-tuned model is not promoted and must not be represented as a successful forensic model.
