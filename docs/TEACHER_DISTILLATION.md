# Teacher distillation pilot

**Current status.** Phase 5 research is closed. Both balanced adapters were evaluated and retained for research. Earlier sections record successive milestones. [Final measurements and deployment decision](PHASE_5_VERIFICATION.md#final-closeout).

The fixed direct teacher is DeepSeek deepseek-flash. The official pricing page identified DeepSeek-V4.1-Flash-1017 at inspection. The alias can move. Confirm the served version before pooling new runs. Section 4.2 permits training other models subject to the terms. Payment comes from granted or topped-up balance. Peak uncached input costs $0.30 per million tokens and output costs $1.20 per million. Check rates and account charges before authorizing a run. [Pricing](https://api-docs.deepseek.com/quick_start/pricing/) and [terms](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html).

From the repository root, use the application Python environment. PowerShell 7 commands follow.

    python -m benchmark.phase5.teacher --limit 20
    $env:DEEPSEEK_API_KEY = Read-Host -MaskInput 'DeepSeek key'
    python -m benchmark.phase5.teacher --limit 20 --approved-pilot

Only run the last command after explicit budget authorization. Repeat the same command to resume. Requests use only regenerated synthetic training inputs. The client reserves one of at most 50 slots in SQLite before each request, limits input bytes plus overhead to 4096 and output tokens to 128, and never retries automatically. The estimate is USD 0.03 for 20 and USD 0.075 for 50 requests. Keep the ledger throughout the experiment. Recreating it resets the local accounting. Confirm aggregate rupee cost including funding minimums, exchange rate, taxes and payment fees fits the authorized cap. No funds were deposited or spent.

Accepted raw text must match the independently designed reference set in its specified order. The ledger retains the prompt, raw response including provider usage, and acceptance reason. Accepted responses export separately to teacher-train.jsonl. This is response-based distillation. The teacher provides text and no intermediate logits. The pilot validates transfer selection only. The optional free pilot uses nvidia/nemotron-3-ultra-550b-a55b:free with enforce_distillable_text, zero maximum token prices and fallback disabled. Its ledger and export are separate. Configure OPENROUTER_API_KEY with Read-Host -MaskInput and run python -m benchmark.phase5.teacher --free-openrouter --limit 20 --approved-pilot. This route has only been dry-run. Inspect the returned provider before comparing any examples. [OpenRouter policy and routing](https://openrouter.ai/collections/distillable-models).

## Verified pilot and scale-up estimate

The ledger contained 20 reservations with 20 successful completions. It recorded 17 accepted responses and three scenario mismatches. Every returned model field was deepseek-flash. The ledger could not identify an immutable server revision. Cache hits accounted for 128 of 7,533 input tokens. There were 183 output tokens, 7,716 total tokens and no separate reasoning counter. The 17 exports matched accepted ledger rows, had unique prompts, and had the same structured answers as their authored counterparts. No malformed export or duplicate prompt was found.

Peak-rate estimate for the completed pilot is USD 0.002442, or approximately USD 0.001221 at off-peak rates. The ledger contains usage rather than invoices. Any amount debited from the account or charged for funding requires provider reconciliation.

The versioned scale-up targets 360 balanced acceptances. An 85% pilot acceptance rate implies about 424 attempts, or approximately 509 with 20% allowance for failed or rejected attempts. There are no automatic retries. At measured pilot usage the cumulative peak-rate estimate for 510 new attempts is USD 0.065. Expanded outputs may be longer and acceptance may change. The conservative cumulative reservation is USD 0.795 including 20 legacy reservations. Confirm conversion, funding charges and taxes against INR 200 before approving any calls. The two fees are estimates for planning and the local cap respectively. Pricing source is linked above.

    python -m benchmark.phase5.teacher_scale --limit 510

After explicit fresh approval only, with the environment key configured and the same ledger retained:

    python -m benchmark.phase5.teacher_scale --limit 510 --approved-total-usd 0.795

Repeat the same command to resume. To export existing results without making calls:

    python -m benchmark.phase5.teacher_scale --export

Use this versioned client exclusively for new calls in this experiment. A new SQLite ledger tracks unique requests, raw usage, outcomes and reservations, and reads the legacy pilot count without changing it. The teacher solves each task and chooses between two prevalidated limited phrasings. It receives no solution and exports a sample only when its answer matches the independent label. The phrasing change is modest and may contribute little beyond independent labels. Balanced exports match source cases, task types and sample counts between arms and reside in a fingerprinted pair directory.

## Completed scale-up ledger audit

The preserved pilot contains 20 completions and 17 accepted rows. Scale-up contains 510 completions and 251 accepted rows, with 259 rejected by label or schema. All 530 completions report deepseek-flash and stop. The immutable served model revision and actual account debit are absent from the ledger. Cumulative usage is 217,495 input tokens, including 128 cached hits, and 10,990 output tokens. A separate reasoning count was absent. The combined estimate is USD 0.078399 at peak token rates or USD 0.039199 at off-peak rates. This excludes funding charges. No paid calls ran during this audit. [Published token rates](https://api-docs.deepseek.com/quick_start/pricing/).

Accepted scale-up examples comprised 87 empty TRANSFER, 77 positive TIME_ORDER, 58 empty CALL_BEFORE and 29 positive CALL_BEFORE. Every one of the 231 persisted teacher rows matched an accepted response. The quota balanced type, but omitted balancing answerability. The treatment uses a teacher-selected scope-preserving question wrapper around authored content and an independently checked answer. This is a limited teacher-assisted condition, and the completed experiment provides no evidence of a quality advantage.

The scale-up and pilot together consumed 228,485 tokens across 530 completed requests, with 268 accepted responses. The user reported dashboard figures of USD 0.03 usage and USD 1.96 remaining balance. These are displayed account figures. The token-rate reconstruction above is a conservative estimate without invoice reconciliation.
