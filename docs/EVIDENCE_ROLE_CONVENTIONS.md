# Evidence role conventions for prospective evaluation

Use roles independently of claim identity and verdict. Preserve original labels, role scores and bytes for earlier experiments.

| Role | Meaning | Review and scoring convention |
|---|---|---|
| Decision support | A record explicitly cited by the installed rule to justify its outcome. | Score a set of exact source locators. A record may also bind a claim field. |
| Contradiction | A record showing an incompatible observation or a definite contrary result. | In a conflict, preserve opposing observations. Review whether the benchmark requires an oriented pair or an unordered disagreement set. |
| Claim anchor | A specific record bound through a typed claim field, such as a payment selected for CALL_BEFORE. | Score bindings separately from support. A bound anchor may be essential even when the rule cites it only as a binding. |
| Interval operand | One of the observations whose possible UTC interval participates in a duration comparison. | Role is symmetric for TEMPORAL_CORRELATION. Preserve both operands and exact locators. Graph v3 serializes native locators without changing verdict precedence or temporal bounds. A reviewer can annotate interval_operands separately. |
| Duplicate observation | A separate acquisition/locator with equivalent fields for one underlying record. | Preserve distinct observations and acquisition IDs. Deduplicate underlying answer identities separately. An exact-record task cannot exchange observations simply because their values match. For discovery, explicitly adjudicate any eligible alternative representative before freeze. |
| Source locator | A logical CSV record or the existing native provenance locator. | Keep the acquisition ID and source SHA-256 alongside the locator. Native line profiles can carry half-open original byte spans; JSON arrays use their parser's native locator instead. Never substitute a normalized text offset. |

## Phase 6C.2 audit

- merchant-1-injected-q01 retained a conflicting verdict and exact answer set. Support and contradiction roles failed exact matching. For a transaction-ID conflict, presentation order can depend on generated event IDs. That orientation does not change the disagreement. The historical rows contain pass/fail metrics, so the exact receipt orientation is explained from the implementation and reference, without overwriting those rows.
- dispatch-1-clean-q05 found the two distinct equal-amount transactions and kept exact decision support, but a duplicate could be selected as the exact discovery representative. The frozen engineering score retained the anchor mismatch. Do not relabel either historical case.
- The external review reported 28 targeted graph, native replay and custody tests passing independently. It identified missing native locators on successful numeric correlation evaluation and this branch reproduced the omission in the v1/v2 representation. An earlier replay could still reconstruct the locator from original bytes; the node-reference view failed to show it. The v3 regression verifies byte slicing and rejects a re-signed locator edit. v1/v2 replay reproduces their original representation rather than retrofitting fields.

Reviewers still need to adjudicate support-versus-anchor for compound questions, conflict orientation, when equivalent duplicates are interchangeable, and what should count as support versus operands when the interval result is uncertain. Treat distinct role metrics as distinct outcomes even when they refer to the same observation.
