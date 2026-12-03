# Phase 5 verification

**Current status.** Phase 5 research is closed. Both balanced adapters were evaluated and retained for research. Earlier sections record successive milestones. [Final measurements and deployment decision](PHASE_5_VERIFICATION.md#final-closeout).

**Partial pass.** Live local development inference and retrieval measurements are available. The central response-distillation comparison still requires teacher data, gated student weights, training and adapter evaluation.

| Development experiment | Queries | Valid | Citation precision | Citation recall | F1 | Exact scope | Correct abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Compact selector before verification | 120 | 116 | 0.640 | 0.981 | 0.774 | 0.658 | 0/25 |
| Original structured schema, paired subset | 12 | 12 | 0.750 | 0.900 | 0.818 | 0.667 | 0/3 |
| Compact selector, paired subset | 12 | 12 | 0.625 | 1.000 | 0.769 | 0.667 | 0/3 |

All runs used the existing Ollama gemma3:4b digest starting 68ceab7e468a. Median latency across 120 compact calls was 0.471 seconds. Four responses repeated an alias and failed validation. Median latency across 12 baseline calls was 5.38 seconds. The paired subset is the first development case. It uses matched evidence, seed and temperature, with different response budgets and prompt shapes. The baseline uses the existing schema and system prompt on the shared retrieval packet. Paired citation scoring requires VERIFIED success and a single matching citation. Unverified or otherwise incorrect proposals contribute errors. These metrics measure transfer selection in this corpus. Scope agreement is exact set equality. Relevance to the question remains essential even when a transaction exists. No advantage in precision or abstention was demonstrated.

## Reproduce

From the repository root in the application environment:

    python -m benchmark.phase5.v2
    python -m benchmark.phase5.selector_dev --limit 120
    python -m benchmark.phase5.paired_dev
    python -m benchmark.phase5.score_v2
    python -m pytest -q
    python -m pip check
    git diff --check

The selector limit controls new requests per invocation. Local Ollama must be available on port 11434. Generated cases, inferred text, prompts, reference maps, gated decisions and experiment databases are under benchmark_runs/v2. No v1 result was changed. Run directories for all Phase 5 materials are ignored. The foundation and v1 benchmark files are checkpointed in Git at a7bda51. No push was performed.

## Training and deployment evidence

No teacher calls, payments, adapter artifact, training loss, training VRAM measurement or specialized deployment. The isolated Python 3.12.16 environment passed pip check, and PyTorch 2.8.0+cu128 confirmed CUDA access. The actual two-step smoke invocation stopped at HTTP 401 while fetching the gated configuration, before any optimizer step. This blocks C, D and E. An RTX A1000 reported 6975 MiB free at initial inspection. This is available memory before training. The tests passed with 102 passed and one Windows symlink skip in 13.64 seconds, including a mocked teacher reservation and cache-resume test. The application environment passed pip check.

The original v1 evaluation is in EXPERIMENTAL_RESULTS.md. Never pool it with this transfer-only development experiment. Broader scenario diversity, embedding retrieval, independent human review, and comparisons of C/D/E remain outstanding. Keep the final families reserved through this work.

The follow-up verified the saved two-step adapter and corrected loss accounting before new training. See [the artifact and masking audit](PHASE_5_FOLLOWUP.md). Matched pilots and new cloud calls are pending.

## Ten-step model selection audit

All 120 original untuned responses began with a Markdown fence. Of 118 closed standalone fences, 101 interiors parsed as JSON but violated the claim schema, 15 interiors were invalid JSON and only two matched the schema. Both of those were correct. The original strict score remains 0/120. Raw responses included alternate object shapes, party names and source types in place of aliases, and even Python tuple syntax. The evaluator loads the pinned instruction-tuned checkpoint, applies the native user/model chat template, slices generated IDs after the input, skips special tokens during decoding and allows 96 new tokens. Completed fences dominate the cache. It does not log historical EOS IDs, and two responses did not end in a closing fence. Template output and response boundary masking were checked with the saved tokenizer. The first matched rows supervise the exact JSON followed by the Gemma turn terminator and a newline.

| Original development arm | Valid | True positives / 45 | Selected | F1 | Correct empty / 75 | Incorrect empty / 45 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Untuned | 0 | 0 | 0 | 0.000 | 0 | 0 |
| Authored | 104 | 17 | 23 | 0.500 | 60 | 21 |
| Teacher-assisted | 97 | 12 | 18 | 0.381 | 61 | 18 |

Both arms had zero correct TRANSFER and CALL_BEFORE selections among 15 and 10 positives respectively. Authored produced intentional empty answers on 14/15 TRANSFER and 7/10 CALL_BEFORE positives. Teacher-assisted produced 9/15 and 7/10. The remaining positive instances for those families were invalid. For instance, validation-claims-0-0 expected [["TRANSFER","e69"]] but both adapters emitted an empty claims list. Validation-claims-1-4 expected [["CALL_BEFORE","e79","e9"]] but both emitted [["TIME_ORDER","e79"]], which has the wrong type and arity. These row packets contain both required aliases where applicable. Stable aliases within each prompt, strict ordered reference comparison and the mask were checked.

Each 231-row arm draws from 43 shared cases, with 77 rows per claim type. All 77 TRANSFER rows were empty labels and all 77 TIME_ORDER rows were positive. CALL_BEFORE had 25 positive and 52 empty. Both had 73 Hinglish rows. Observed step and epoch counts imply 80 exposures per model. The seeded sampler reconstruction gives 27 empty TRANSFER, 25 positive TIME_ORDER, 18 empty CALL_BEFORE and 10 positive CALL_BEFORE examples. There was no historical per-sample trace, so only aggregate exposure is directly attested. The filtering step preferentially accepted certain types of answer. It eliminated positive TRANSFER supervision and TIME_ORDER abstention before training. CALL_BEFORE had ten reconstructed positive exposures and examples of type and arity confusion, so missing positives alone cannot explain its result. This incomplete pass and short schedule limit causal conclusions.

The separate few-shot formatting diagnostic ran six synthetic questions on base Gemma. One answer passed strict structure and zero were correct. Those six questions are excluded from the 66-question confirmation comparison across 22 synthetic cases. No adapter confirmation or balanced optimizer steps ran in this session.

## Final closeout

Both 54-step runs and all three strict evaluations completed. Earlier pending statuses are historical. The constrained comparison reused the same pinned student, templates, question text, evidence packets, greedy policy, token budget and 66-row split. Its finite token grammar uses only the visible alias and source inventory to enumerate legal single propositions and the empty answer. No gold labels enter decoding. The unchanged strict parser scores the raw response. Reproduce from the repository root with the training interpreter:

    python -m training.evaluate_expanded --confirmation --constrained
    python -m training.evaluate_expanded --confirmation --constrained --adapter-run benchmark_runs/v2-claims-2/qlora-authored-54
    python -m training.evaluate_expanded --confirmation --constrained --adapter-run benchmark_runs/v2-claims-2/qlora-teacher-54
    python -m benchmark.phase5.closeout

In the table, hits count exact ordered proposals, including their aliases. Precision divides hits by proposals, recall divides hits by expected proposals. A zero denominator is undefined. Discovery labels measure selection against synthetic records. Explicit verification requests score correct propositions to submit, including requests expected to be refuted. They supply no verified positive findings.

| Protocol | Arm | Task | Valid | Hits / proposals / expected | F1 | Exact | Correct empty | Incorrect empty | Median s |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| plain-v1 | base | all | 0/66 | 0/0/32 | 0.000 | 0/66 | 0/34 | 0/32 | 2.514 |
| plain-v1 | base | discovery | 0/54 | 0/0/20 | 0.000 | 0/54 | 0/34 | 0/20 | 2.514 |
| plain-v1 | base | verification request | 0/12 | 0/0/12 | 0.000 | 0/12 | 0/0 | 0/12 | 2.407 |
| plain-v1 | authored | all | 58/66 | 9/20/32 | 0.346 | 31/66 | 22/34 | 16/32 | 0.639 |
| plain-v1 | authored | discovery | 49/54 | 1/11/20 | 0.065 | 23/54 | 22/34 | 16/20 | 0.624 |
| plain-v1 | authored | verification request | 9/12 | 8/9/12 | 0.762 | 8/12 | 0/0 | 0/12 | 1.350 |
| plain-v1 | teacher | all | 54/66 | 11/27/32 | 0.373 | 25/66 | 14/34 | 13/32 | 1.304 |
| plain-v1 | teacher | discovery | 44/54 | 4/20/20 | 0.200 | 18/54 | 14/34 | 10/20 | 1.277 |
| plain-v1 | teacher | verification request | 10/12 | 7/7/12 | 0.737 | 7/12 | 0/0 | 3/12 | 1.427 |
| finite-json-v1 | base | all | 66/66 | 0/5/32 | 0.000 | 29/66 | 29/34 | 32/32 | 0.637 |
| finite-json-v1 | base | discovery | 54/54 | 0/5/20 | 0.000 | 29/54 | 29/34 | 20/20 | 0.640 |
| finite-json-v1 | base | verification request | 12/12 | 0/0/12 | 0.000 | 0/12 | 0/0 | 12/12 | 0.634 |
| finite-json-v1 | authored | all | 66/66 | 10/28/32 | 0.333 | 32/66 | 22/34 | 16/32 | 0.662 |
| finite-json-v1 | authored | discovery | 54/54 | 1/16/20 | 0.056 | 23/54 | 22/34 | 16/20 | 0.650 |
| finite-json-v1 | authored | verification request | 12/12 | 9/12/12 | 0.750 | 9/12 | 0/0 | 0/12 | 1.308 |
| finite-json-v1 | teacher | all | 66/66 | 12/39/32 | 0.338 | 26/66 | 14/34 | 13/32 | 1.129 |
| finite-json-v1 | teacher | discovery | 54/54 | 4/30/20 | 0.160 | 18/54 | 14/34 | 10/20 | 1.124 |
| finite-json-v1 | teacher | verification request | 12/12 | 8/9/12 | 0.762 | 8/12 | 0/0 | 3/12 | 1.309 |

The grammar achieved full formatting validity in every arm. Base Gemma missed all 32 expected propositions. The adapters selected additional incorrect citations under constrained decoding, reducing precision relative to their strict results. The authored arm more often abstained correctly; the teacher arm recovered more proposals at a greater false-positive cost. Neither is promoted. Low loss on four fixed monitoring examples cannot establish generalization. The treatment changed question phrasing on 155 of 288 matched items and provides no evidence of broad forensic knowledge transfer.

Research evaluation and artifact verification are complete. Production acceptance and a validated specialized GGUF deployment remain unmet. Preserve both adapters locally, gemma3:4b and the original proposer. This confirmation set is now inspected development data. No reserved final cases were accessed. The final suite passed 109 tests with one Windows symlink skip; both environments passed pip check.
