# Model recovery

The historical Qwen3 base, smoke adapter, and full adapter results remain immutable. Their 0/8 strict validity was caused primarily by inference-contract failure: default thinking consumed the small generation budget, MLX CLI output was not an application JSON envelope, and the training/inference template contract was not proven equivalent. Some training examples also exceeded the 512-token limit.

The corrected development configuration is Qwen3 chat formatting with `/no_think`, greedy decoding, seed 42, a bounded larger output budget, and raw-output capture before parsing. The first corrected health check returned complete JSON, but the matched historical evaluations remain failed. No adapter is promoted and no additional training was justified by format recovery alone.

Launch examples:

```bash
/Users/sujal/projects/ProofTrail/.mlx-venv/bin/python -m mlx_lm.generate --model Qwen/Qwen3-1.7B --max-tokens 256 --temp 0
ollama run gemma3:4b
```
