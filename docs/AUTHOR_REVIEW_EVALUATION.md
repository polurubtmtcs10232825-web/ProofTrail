# Preliminary author-reviewed evaluation

This protocol evaluates nine scoped questions over two new fictional investigations with eight source records. The independent final evaluation remains pending under its existing protocol. All results from this exercise must carry the label **Preliminary author-reviewed evaluation without independent validation**. Author confirmation records a personal check of the source. There is no independent agreement, adjudication, inter-rater statistic or evidence of generalization.

## Review the worksheet before inference

The packet is under benchmark_runs/author-review-v1. Keep dataset.json unchanged. In author-worksheet.json edit only expected_verdict, expected_claims, evidence_references, rationale, ai_assistance, ai_notes, author and confirmed. Keep the question and typed scope fixed. If one seems wrong, record the concern and pause before freeze.

1. Read the question and scope. Locate the matching case under evidence/library or evidence/observatory. Read the original CSV, paying attention to payment ID, direction, status, exact amount and time precision. For a broad search, check all eligible rows. For chronology, inspect both timestamps and consider overlap.
2. Use observations.json to map each cited CSV logical row to its event_id. Logical row 1 is the header. Enter the material event IDs in evidence_references, including contrary records when applicable. Use JSON strings inside arrays.
3. Enter VERIFIED, REFUTED, INSUFFICIENT, CONFLICTING or AMBIGUOUS and explain the reasoning in your own words. Weak or missing evidence can warrant abstention. Several plausible matches to a singular request can warrant ambiguity.
4. Enter expected_claims as an array containing one object per expected verified finding. Each object has a claim with the existing typed fields and a record_ids array with its complete set of supporting event IDs. For plural transfer discovery keep the scope broad and give each expected finding its own transaction_id in its claim. A positive exact check can usually copy its scope into claim. Leave expected_claims as [] when the expected verdict is anything other than VERIFIED.
5. Set ai_assistance to NONE or AI_ASSISTED. If assisted, name the model or tool and describe its contribution in ai_notes, including an interpretation or claim draft it helped with. With either setting, check each accepted value manually against the original CSV. Avoid viewing any output from the evaluated arms before labels are frozen.
6. Enter your name consistently in author and set confirmed to the JSON boolean true only after checking that row. A blank or incomplete row blocks validation.

An expected_claims entry for a fictional transfer in an unrelated example would look like this. Replace the example citation with an actual event ID for the evidence under review.

~~~json
[
  {
    "claim": {
      "type": "TRANSFER", "sender": "example-a", "receiver": "example-b",
      "amount_minor": 950, "currency": "INR", "status": "SUCCESS",
      "transaction_id": "example-receipt"
    },
    "record_ids": ["actual-supporting-event-id"]
  }
]
~~~

## PowerShell from the repository root

The packet has already been created locally. The guarded prepare command is also usable in a fresh checkout. Close your editor after saving the worksheet. Have the existing local Ollama and gemma3:4b available for freeze, evaluation and result export.

~~~powershell
$py = '..\phase1a-verification\Scripts\python.exe'
$root = 'benchmark_runs\author-review-v1'
if (!(Test-Path -LiteralPath $root)) { & $py -m benchmark.author_review prepare }
explorer.exe "$root\evidence"
notepad "$root\author-worksheet.json"
# After manually completing all nine entries:
& $py -m benchmark.author_review validate
if ($LASTEXITCODE -ne 0) { throw 'Resolve worksheet errors before freezing' }
& $py -m benchmark.author_review freeze
if ($LASTEXITCODE -ne 0) { throw 'Freeze failed' }
# Keep the printed SHA-256 in a separate trusted record.
$digest = Read-Host 'Paste the externally recorded author-review freeze digest'
& $py -m benchmark.author_review evaluate --authorized-author-inference --trusted-freeze $digest
# The same evaluate command resumes completed signed scopes.
& $py -m benchmark.author_review metrics --authorized-author-inference --trusted-freeze $digest
Invoke-Item "$root\results-$digest\exact-set.svg"
~~~

Completed scope results retain the prompt, captured model response, rejected items, decisions, replay and stage timings. Keep the signing key local. To independently replay an exported result, copy its bundle and supply the public key from the separately trusted freeze record. The replay CLI requires no model or original database.

~~~powershell
$trustedPublicKey = Read-Host 'Public key from the trusted freeze record'
$bundle = Read-Host 'Path to a result .ptbundle'
& $py replay_bundle.py $bundle --trusted-key $trustedPublicKey
~~~

## Freeze and interpretation

Freeze fingerprints raw evidence, observations, scopes, labels, code, the dependency lock, exact per-question prompt payloads, retrieval configuration, model tag digest and local Ollama version. Payload identity and model metadata are rechecked during inference. The signature for cached scopes ties them to one freeze. This is a local reproducibility control. It relies on a trusted host and model service and does not independently certify human review.

AI and combined share captured proposals. Precision, recall, F1 and exact-set accuracy use deduplicated propositions with exact supporting event sets after replay. An incorrect citation set counts as one FP and one FN. Two empty sets are an exact match; ratios with zero denominator are blank. Verified finding coverage is TP divided by gold findings. Explicit verdict accuracy uses the explicit-check rows, including the ambiguous singular check. Empty positive output counts as incorrect abstention when a verified answer was expected; model failures are recorded separately. Correct abstention is defined at the finding level. For explicit negatives, verify the separate verdict accuracy field as well.

AI citation accuracy measures confirmed proposal citations against replay support for accepted verified AI-origin items. The result CSV also records rejected items by count, including attempts to change scope, and unsupported discovery submissions that failed the verifier. Explicit negatives are excluded from the latter count. Use by-mode.json for pooled counts and rates, metrics.csv for per-question results, and summary.json for category breakdowns. The runtime starts from a prepared snapshot, with retrieval, inference, verification, proof export and replay stages; the combined arm excludes the shared inference time. The inference stage includes model identity checks. Registration, human review and scope preparation are outside that runtime.

The fictional cases were designed for this exercise and the author can see their design. Small sample size, author influence, optional AI-assisted annotation, known scope and shared proposals limit the claims this exercise supports. Do not merge these results with independent or earlier benchmark results.
