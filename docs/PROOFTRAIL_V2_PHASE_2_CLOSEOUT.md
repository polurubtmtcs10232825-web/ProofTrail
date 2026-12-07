# ProofTrail 2.0 Phase 2 closeout

## Verdict

**PARTIAL.** The benchmark schema, generator, scorer, tests, synthetic pilot, resource budgets and bounded local Gemma subset are in place. Phase 2 is not a PASS because the deterministic application baseline was not directly executed against the new schema, the full regression environment lacks `cryptography`, no independent review occurred, and no external forensic scenario was evaluated.

## Benchmark audit

`benchmark/vdea_bench.py` generates 64 cases from 16 scenario families with four verdicts per scenario. Cases and answer keys are separate JSONL files; the manifest records seed and SHA-256 digests. The generator is deterministic and uses no protected or external data. The five benchmark tests cover reproducibility, schema/partition, duplicate IDs, answer references, alternative support sets, default-baseline behavior, missing predictions, malformed outputs, timeouts, and answer-key separation.

The earlier keyword claim-resolution value of **0.25 is not genuine claim resolution**. `keyword_baseline` always emits `INSUFFICIENT`; exactly 16/64 gold labels are `INSUFFICIENT`. The value is therefore the majority/default-class rate. Its retrieval support metrics (precision 0.537, recall 0.833, F1 0.653) are still descriptive of selected references, but they must not be described as forensic reasoning performance. The scorer now reports expected-question denominators, missing predictions, malformed outputs, and timeouts, and accepts declared alternative support sets.

The benchmark contains diverse family labels, but the current generator reuses a common record template across families. It is suitable for schema/pipeline testing, not strong generalization evidence. Scenario/template/entity leakage across future partitions must be prevented; this development set must not become a final test set.

## Ollama and Gemma pilot

The installed executable is `/usr/local/bin/ollama`, client version `0.40.21`. The local service was already listening; an attempted `ollama serve` returned `bind: address already in use`. The local model inventory reported:

| Field | Value |
|---|---|
| Model | `gemma3:4b` |
| Digest | `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7` |
| Size | 3,350,272,403 bytes (~3.4 GB) |
| Quantization | Q4_K_M GGUF |
| Context | 131,072 |

A predeclared four-case synthetic subset ran with temperature 0, seed 42, `num_predict=128`, `num_ctx=4096`, JSON schema output, and a 30-second request limit. All 4/4 responses were structurally valid; claim resolution was 2/4 (0.50). Support citation counts were TP=5, FP=6, FN=2: precision 0.455, recall 0.714, F1 0.556. Mean latency was 2.789 seconds (range 1.699–5.039 seconds). No timeout occurred. This is a four-case pilot, not a model benchmark or superiority claim.

## Deterministic baseline interpretation

The existing deterministic verifier and replay system is substantial and has its own historical development results, but the new synthetic benchmark’s evidence schema is not directly ingestible by the production registration/ingestion pipeline. It was therefore not artificially adapted for this closeout. Existing deterministic capability remains documented separately; a fair comparison requires registering the benchmark through approved ProofTrail profiles and scoring typed claims/replays, which is a future external-case task.

## Dual-model closeout direction

Model A remains Gemma 3 4B. Model B is not yet trained or integrated; candidate selection is deferred to Phase 3 feasibility tests. The comparison must be independent, sequential on the 16 GB Mac, snapshot-identical, budget-matched, and passed through one shared verifier/replay path. Automatic dataset profiling and incremental analysis are product designs, not implemented features in this closeout.

## Regression and blockers

New benchmark tests: **5 passed** using:

```text
python3 -m pytest -q -p no:cacheprovider tests/test_vdea_bench.py
```

The full suite was attempted and stopped during collection with 19 import errors because the active Python 3.14 environment lacks `cryptography`. No dependency was installed, consistent with the phase restrictions. The exact blocker is environment setup, not a demonstrated application regression.

No application source, evidence, model weights, protected benchmarks, credentials or signing keys were added. Git author name/email are not configured, so no commit was created. Configure them explicitly before checkpointing, for example `git config user.name "Your Name"` and `git config user.email "you@example.invalid"`; do not invent or borrow identity values.
