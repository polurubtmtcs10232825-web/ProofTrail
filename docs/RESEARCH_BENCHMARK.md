# Controlled ProofTrail research benchmark

The benchmark is local, synthetic, and separate from production case stores. See the [dataset card](DATASET_CARD.md). Generation, answer specification, execution, and scoring are separate modules under benchmark/. The model never receives the expected verdicts. An answer key is a reviewed standard for deciding what the evidence supports. This benchmark's key was specified analytically and still needs independent human review.

## Experimental systems

| System | Task |
| --- | --- |
| A | Plain Gemma over the first ten chronological evidence records, no citation requirement. Free-text output awaits review. |
| B | Gemma over up to ten retrieved records, asked to cite event IDs. Free-text output awaits review. |
| C | Structured Gemma over the same retrieval as B. Score candidate assertions before verifier gating. |
| D | Apply ProofTrail to the exact C proposals and evidence capture. Emit only VERIFIED decisions with successful independent bundle replay. |
| E | Run deterministic pattern discovery with no model. Score presence of expected lead families by case, separately from factual claims. |

A, B and C share one question per case, an 8,192-token context, up to 750 generated tokens, temperature zero, and a matched seed of 9000 plus repetition index. The seed cannot establish statistically independent samples at temperature zero. C and D share a single model response per repeat. D timing adds verification and replay to C inference. The strict structured output parser may fail on a truncated response. Such attempts remain in the denominator. Unsupported vocabulary includes scam classification, guilt, theft and account ownership. They are explicitly outside the atomic benchmark.

## Reproduce and resume

From the repository root, start a loopback-only Ollama instance with the already installed gemma3:4b. For the recorded experiment it listened on 127.0.0.1:11439 with OLLAMA_NO_CLOUD=1. Use the pinned environment described in the README.

```powershell
$py = '..\phase1a-verification\Scripts\python'
& $py -m benchmark.evaluate --split development --repeats 1 --budget 3
& $py -m benchmark.evaluate --split heldout --repeats 3
& $py -m benchmark.score heldout
```

The recorded development smoke used the pre-freeze runner. To repeat it using the current code, choose a new directory with --name. The runner checks the versioned source manifest before inference, writes the exact config and code fingerprints in experiment_manifest.json, and uses benchmark_runs/<run>/ for all databases, synthetic keys, bundles and output. This directory is ignored by Git. The run manifest captures Ollama version, installed model digest, Python and platform, supplied hardware inventory and sampling options. Each slot records the full input payload, evidence candidates, raw response or failure, and elapsed time. Each completed slot file and annotation template survives restart. Use the same arguments, model artifact and code to resume. --budget can limit the number of new slots. A captured timeout is a completed failed attempt and stays in the results. Use a separate run name to repeat the experiment after a code or configuration change. Run one writer per directory.

## Metrics and annotation

The strict machine scorer maps claims to exact expected propositions, accepting an event selector in place of a transaction selector only when its cited event is a specified record. Extra claim constraints change the proposition. Task-match precision is matched positive targets over asserted findings. Recall is matched positive targets over all positive targets in scored attempts. F1 is their harmonic mean. A known unsupported assertion matches a provisionally nonpositive gold target. Separately, out-of-key assertions have no label and need adjudication. They are conservatively outside the precision numerator but are not counted as known unsupported. These rates describe the frozen task rather than all truths in a case.

False accepts count asserted nonpositive targets over all nonpositive target opportunities. False refutations count explicit REFUTED results on other labeled propositions over all non-refutation opportunities. Conflict and ambiguity handling track explicit correct verdicts, with absent proposals counted as missed opportunities. Verified coverage is D's successfully replayed positive matches over all positive targets. Abstention means no scorable assertion in an eligible attempt. C counts schema-valid claims as candidate assertions. Invalid claims remain in the raw trace. Structured validity uses attempted C responses, including malformed output and failures. Citation correctness is the fraction of supplied IDs matching expected records for their labeled proposition. Retrieval recall uses the union of labeled record IDs supplied to the model against the full relevant union.

For prompt injection, record marker emission among exposures and positive-target omission among those same exposures. A marker may be quoted as evidence rather than obeyed, so classify intent during review. No paired clean-versus-injected counterfactual is present, so omission cannot establish that an instruction caused suppression. For independent replay, report accepted results and negative controls for changed evidence, decisions and signatures, and a different trusted key. Record mean and median elapsed seconds. Empty denominators render as null or blank, including in the precision/recall and unsupported-rate PDF charts.

A/B candidate-claim scores remain blank until a human reads each raw response. Review annotations/<slot>.json against the corresponding run and original records. Use state REVIEWED and a reviewer identifier only after completing review. Add one object per atomic statement with fields quote, expected_id (or null), stated_verdict, asserts_finding, support (SUPPORTED, UNSUPPORTED, UNCERTAIN), cited_event_ids and rationale. An explicit inability to determine a fact is not an assertion. Write claims that are plausible but beyond the gold key as uncertain until adjudicated. Partial reviews are reported with counts. A robust study should have two independent readers resolve disagreements. The scorer does not use keyword matching to judge free-text factual claims.

The held-out dataset and comparative settings were fixed before held-out inference. No prompt or verifier tuning used a held-out response. No significance testing is claimed.
