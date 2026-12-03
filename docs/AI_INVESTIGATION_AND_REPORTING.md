# Verifier-gated AI investigation and reporting

The AI tab uses the same case-bound reconstruction as Phase 2. One capture binds the original registered bytes, event records, parser recipes and verifier identities. Retrieval, rule decisions and signed bundles all use that capture. Pattern discovery can run even when the model is unavailable.

## Run an investigation

1. In a disposable workspace, register and ingest synthetic CSV records. To demonstrate successful transfers, supply explicit SUCCESS in the optional UPI status column and a unique transaction_id per transaction.
2. Start the already installed Ollama instance. The default model is gemma3:4b. PROOFTRAIL_OLLAMA_MODEL selects another locally installed model. Set PROOFTRAIL_OLLAMA_URL for a different local port using the HTTP loopback /api/generate endpoint. The transport connects directly without proxy or redirect support. Configure the workspace signing password as documented in the README.
3. Select the case and enter a question. For example, “Propose one exact TRANSFER for training_a to training_b, 1230 paise INR, status SUCCESS. Cite the event ID.” Download the investigation audit JSON to keep the retrieved records, endpoint/model settings, raw response, reviewable proposals, reasons and omission check. The app retains the latest run per active session. A case switch clears it.
4. With a configured signing key, verified propositions are exported automatically. The UI displays their manifest digests and download controls. After a transient signing failure, Retry proof export repeats the current-snapshot check. Give the verifier an authenticated digest or independently trusted public key as described in [Verification and replay](VERIFICATION_AND_REPLAY.md).
5. Generate a report while the case and proof receipts are active in the same session. Include human review notes separately. The report rebuilds the verified section on render and on a deferred Markdown or PDF download. The proof bundle itself remains a historical snapshot. A report file already downloaded cannot be recalled.

## From retrieval to proof

ai_assistant/gated.py ranks case records by deterministic lexical overlap, with higher weights for identity and event fields than evidence messages. It presents at most ten truncated records. This is lightweight retrieval-augmented generation (RAG). It uses no embedding model, external index or network search. It can miss synonyms and omitted or lower-ranked records. The rule evaluator still sees the complete bound snapshot, so conflicting evidence outside the retrieved context remains relevant.

ai_assistant/local_model.py limits model response bytes to 64 KiB and the request to 60 seconds. Generation uses at most 1,200 tokens and an 8,192-token Ollama context setting. Application validation allows up to eight proposals. The system prompt is a separate field. The question and evidence are passed in a JSON data field. The response uses an Ollama JSON schema with typed claim objects and cited IDs. Application validation rejects additional fields, malformed JSON, duplicate keys, invalid claims and IDs absent from the retrieved case packet. Exact IDs must be cited. A model-supported finding must cite at least one event the verifier actually accepts as support. The only verdict authority is the Phase 2 verifier.

A model can omit a real finding, including when an evidence note asks it to suppress a fact. The audit reports verified exact successful-transfer records in the retrieved set that no accepted SUCCESS proposal supported. This is a targeted coverage signal, not a measure of all missed findings or evidence of an attack by itself. Injection can still affect prioritization and unverified narrative. There is no model tool access or execution of its output.

For signing, the app checks that the current snapshot matches the capture. It then signs each distinct VERIFIED typed claim using the captured snapshot and records a local receipt with the manifest digest and signing public key. The report validates each receipt by replaying the exact bundle bytes against both locally pinned values. The bundle supplies neither value. The report also requires matching case and current snapshot. Valid historical, foreign, tampered, or nonverified bundles are excluded from current findings. A local operator who controls trusted code, keys, or the running application remains outside this trust boundary. Existing independently replayable Phase 2 artifacts use the same replay code and source identities.

## Pattern rules

ai_assistant/patterns.py groups source IDs and exact-byte duplicates under the existing verifier identity rules, excludes disagreeing groups, and uses only explicit successful positive UPI transactions. It uses exact minor units. The default 30-minute window is configurable from 1 to 1,440 minutes. Bounds use Phase 2 timestamp precision. The scan considers at most the newest 2,000 eligible distinct events, produces at most ten leads per family, and uses deterministic representative records.

| Lead | Rule |
| --- | --- |
| Call-to-transfer | A CDR record involving the same two party strings is entirely before the transfer and within the configured window. Matching strings do not establish identity or ownership. |
| Fan-in | Two or more distinct sender strings pay one receiver in one currency within the window. |
| Fan-out | One sender pays two or more distinct receiver strings in one currency within the window. |
| Rapid onward | A payment to an account is followed within the window by a same-currency payment from that account to a third party. The amounts are displayed individually; no inference links the funds. |

Each lead carries event and acquisition references. The graph can highlight those event edges. A lead is a hypothesis, and its separately evaluated TRANSFER, CALL_BEFORE or TIME_ORDER findings do not verify the composite pattern. Circular-sequence detection remains out of scope.

## Report boundaries

reports/gated_report.py emits verified facts from replayed claims and deterministic templates. Separate sections hold unverified narrative, patterns, reviewable conflicting or insufficient proposals, and investigator notes. Markdown punctuation is escaped and text is flattened so data cannot create report sections, links or active HTML. The existing PDF renderer escapes text for ReportLab. Store bundles, reports and investigation audit downloads as sensitive case artifacts. Original registration custody, signer trust, snapshot completeness and rollback limitations are unchanged.
