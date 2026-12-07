# ProofTrail 2.0 evaluation protocol

Version: `prooftrail-v2-eval-v1`, development pilot only.

## Hypotheses and outcomes

H1: verifier-directed retrieval improves required-evidence recall over ordinary retrieval at matched budgets. H2: it improves correct claim resolution over the v1 pipeline. H3: it reduces unsupported conclusions without merely increasing abstention. H4: domain fine-tuning improves selection and structured claims against the same base checkpoint. H5: fine-tuning and VDEA have separable and combined effects. H6: replay integrity survives manipulation, conflicts, and adversarial evidence text.

Primary outcomes, fixed before final evaluation: required-evidence recall, claim resolution, unsupported-claim rate, and independent replay success. Secondary outcomes: support precision, citation completeness, contradiction/temporal/multi-hop accuracy, appropriate abstention, structured validity, latency, calls, records, tokens and peak memory.

Metrics are micro-aggregated over typed claim references and reported with scenario-level paired bootstrap intervals when sample size allows. Malformed output is invalid, timeout is a failure, and missing predictions remain in denominators. Risk-coverage curves report resolution and unsupported rate as coverage changes; abstention is not a free accuracy gain.

## Arms and budgets

Model arms: unchanged Gemma 3 1B, future fine-tuned 1B, existing Gemma 3 4B (Model A), and future feasible ProofTrail-FM (Model B; candidate Qwen3 1.7B or Gemma 3 1B). System arms: keyword, ordinary semantic RAG, current bounded retrieval, deterministic-only, v1 AI investigation, VDEA without fine-tuning, and VDEA with fine-tuning. Dual-model comparison must run both models independently on the same immutable snapshot and budget. Add graph/iterative baselines only when implemented under the same limits.

Default per-question budget: 12 retrieved records, 3 model calls, 3 retrieval rounds, 6 verifier calls, 30 seconds wall time, and identical prompt/output schema. Report cold and warm timing separately. Cached responses cannot be compared to uncached inference without a cache-status field.

Use the commands below from the repository root:

```text
python -m benchmark.vdea_bench --root benchmark_runs/vdea-dev
python -m pytest -q tests/test_vdea_bench.py
```

The generated manifest records seed and SHA-256 digests. Final evaluation must be examiner-controlled, with answer keys inaccessible to the implementation/training agent. For unknown real cases report coverage, citations, verifier status and replay—not accuracy or confidence.
