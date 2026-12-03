# Verification and replay

The Claims tab evaluates typed claims against original evidence. The Proof tab exports the exact case snapshot, evidence bytes and complete result for offline replay. Both use freeze from reports/proof_engine.py, which delegates evidence-bound processing to reports/bound_proof.py. Rule code lives in verify/typed_claims.py.

## Claim schema and decision rules

All operations require a canonical case UUID supplied separately from the claim. The live verifier checks the registry. Replay validates the UUID and scope within the authenticated manifest. Claims allow only the fields below and the optional clock uncertainty field. Party strings match by trimming and case folding. No phone alias resolution occurs.

| Claim type | Required fields besides type | Optional selectors and semantics |
| --- | --- | --- |
| TRANSFER | sender, receiver, amount_minor (nonnegative integer), currency (three uppercase letters), status (RECORDED, SUCCESS or FAILED) | event_id or transaction_id makes the claim exact. Without a selector, search for a uniquely identifiable matching UPI record group. Exact direction and minor units are required. RECORDED makes no assertion about disposition. Only explicit CSV status values SUCCESS and FAILED establish those recorded dispositions. Blank or other values yield unknown disposition. |
| CALL_BEFORE | party_a, party_b, direction (A_TO_B or EITHER), anchor_event_id | Optional event_id makes it an exact CDR call claim. Otherwise find a uniquely identifiable call before the selected anchor. Calls outside scope, for unrelated parties or demonstrably after the anchor do not refute an existential claim. |
| TIME_ORDER | first_event_id, second_event_id | Exact comparison between two selected events. IDs must differ. |

TRANSFER and CALL_BEFORE accept optional start and end together as a half-open window, using ISO timestamps with an explicit offset. A candidate's entire interval must lie in the window. All kinds accept optional clock_uncertainty_ms (integer zero through 86,400,000) to widen each interval at both ends. The default zero adds no clock-skew margin. UTC datetimes are compared as intervals starting at the observed instant with width based on recorded minute, second, or fractional precision. Strict order requires disjoint intervals; touching half-open intervals are disjoint. This policy assumes the source truncated to its stated precision. It cannot infer clock accuracy or rounding behavior.

Records with equal source type and explicit transaction_id or call_id are grouped within the case. IDs are case-sensitive, with surrounding whitespace stripped from source IDs. Without an explicit ID, matching digest and logical record identify duplicates. Two different rows with the same amount and time remain distinct. A scoped group's different observations about parties, time intervals, amount, currency, kind or recorded status trigger conflict. Identical observations within a group do not count as independent corroboration. The policy assumes explicit source IDs are unique for the source type within the case. Arbitrary cross-provider IDs may require reconciliation before ingestion.

| Verdict | Meaning |
| --- | --- |
| VERIFIED | One fully scoped underlying match or a demonstrated strict time order. |
| REFUTED | A selected record contradicts the requested exact predicate, or strict reverse order was demonstrated. |
| INSUFFICIENT | No scoped evidence, unknown status/order, insufficient resolution, or legacy lineage prevents the decision. |
| CONFLICTING | Records sharing an underlying identity disagree on rule-relevant observations. |
| AMBIGUOUS | A selected identifier is nonunique or more than one underlying record plausibly matches. |
| INVALID | Invalid schema, case UUID or unknown live case. |
| UNSUPPORTED_TYPE | The claim kind is outside the rule allowlist. |
| INTEGRITY_FAILED | Source custody, bytes or reconstructed rows fail verification. |

Results contain stable reason codes, rule and policy IDs, plus supporting and contradictory references with timestamps, original timestamps, provenance, observed parties, and amounts/status where available. Current UPI ingestion supports INR. A different currency does not match. These are decisions about recorded evidence under the specified rules. They do not establish settlement, authenticity, intent or guilt.

## Proof and offline replay

The live verifier reads event rows and provenance in a single SQLite read transaction, then compares them with reconstructed events from every completed acquisition in the selected case. It verifies local custody against the existing ledger before reading the originals. Missing or changed bytes and mismatches prevent trusted findings. Legacy rows conservatively cause an insufficient result and are counted rather than presented as verified data. Only completed ingestions are in the snapshot. Other uploads and failed or pending ingestions do not establish case completeness. Reconcile active writes before exporting. The stores have separate transactions and detected snapshot inconsistencies fail closed.

A .ptbundle is one JSON object, capped at 128 MiB. It contains a versioned manifest and Ed25519 signature. The manifest includes the typed claim, full decision, frozen events, registration metadata, parser recipes, source bytes encoded as Base64 and trusted implementation identifiers. Sorted-key UTF-8 JSON gives a canonical digest without creation timestamps or random proof IDs. Acquisition metadata can contain intake times. Original filenames are display text only. The format accepts no archive entries or extraction paths, and validates acquisition IDs and source-envelope fields.

In a disposable directory containing the exported file, run the CLI from a separately trusted installation of the matching ProofTrail release:

```powershell
python C:/path/to/trusted/ProofTrail/replay_bundle.py training.ptbundle --trusted-key EXAMINER_PUBLIC_KEY_HEX
python C:/path/to/trusted/ProofTrail/replay_bundle.py training.ptbundle --expected-digest TRUSTED_MANIFEST_SHA256
```

Obtain either the raw 32-byte Ed25519 public key or expected manifest digest through an independent authenticated channel. Never accept a key merely because it accompanies the bundle. Key mode verifies the actual signature. Digest mode pins the manifest and does not authenticate the signature bytes. The exporter displays the manifest digest for separate delivery. Keep the private key out of evidence bundles.

Replay checks structure and external trust, checks rule/policy labels and the local source-code fingerprints for parsing and verification, verifies original hashes, reparses all sources in temporary storage, compares the entire frozen snapshot and reruns the rule. It compares the full deterministic decision, not just the verdict. Replay requires compatible Python, cryptography and timezone data, but needs no Ollama, application databases, or network. Source fingerprints compare the installed source files, not the integrity of a compromised runtime. Source timezone data changes can produce a reconstruction mismatch. Use the documented pinned environment.

The verified signature attests to the exported manifest and snapshot supplied by the signer. The bundle does not independently export and authenticate the historical chain or prove the signer disclosed all acquisitions. A trusted signer or source provider may omit evidence, and a valid older bundle can still be replayed. Detect rollback externally by tracking expected digests, chronology or checkpoints. Registration is the existing ledger's signed lifecycle action.

Historical JSON proofs still use the old TRANSFER, CALL and EVENT_ORDER dispatcher with local snapshot assurance. Legacy TRANSFER searched on floating amounts, CALL was an undirected existence check without an anchor, and EVENT_ORDER compared timestamp strings. New TRANSFER specifies exact money and status, CALL_BEFORE requires an anchor, and TIME_ORDER uses intervals. The existing Python entry points remain available to the historical proof path. The UI labels this path separately.
