# Phase 2 verification

**PASS.** The manual claim and proof interfaces use the typed verifier with evidence reconstruction. A separate Python process reproduced the complete decision in a disposable directory containing only the bundle. The independent run used an externally passed public key and no application database or Ollama.

## Environment and results

The Phase 1 verification environment used Windows AMD64, Python 3.15.2 and pytest 8.4.2. The initial working-tree baseline passed 49 and skipped one before Phase 2 edits. The final full suite passed 68 and skipped one on both runs (10.44 and 10.62 seconds). All 19 Phase 2 cases passed. The original eight tests still passed. The existing skipped symlink test requires a Windows privilege unavailable in the sandbox. pip check reported no broken requirements. git diff --check passed. The updated app and standalone CLI were syntax-checked. Live Streamlit interaction was outside Phase 2 verification.

Commands from the repository root:

```powershell
$py = '..\phase1a-verification\Scripts\python'
& $py -m pip check
& $py -m pytest -q
& $py -m pytest -q
& $py -m pytest -v tests/test_verification_replay.py::test_standalone_replay
git diff --check
```

The standalone demonstration passed in 0.56 seconds. It registered synthetic UPI bytes, froze a VERIFIED decision, exported the signed bundle, changed working directory for the child process, passed an external public key, compared the complete returned result, and checked that replay did not create a database there. The current process also verified the bundle under expected-manifest-digest mode.

## Coverage

The verifier tests checked matching, exact contradiction, multiple underlying records, duplicate acquisitions, source-ID conflict, unknown status, currency mismatch, separate and unknown cases, invalid schemas, timestamp precision and configured skew, window boundaries, unrelated calls, duplicate anchors, repeated and reordered input, legacy lineage, changed originals and inconsistent persisted rows.

Bundle tests rejected changed evidence, provenance, snapshots, claims, decisions, invalid signatures, unauthenticated manifest edits, unknown parser and policy labels, wrong verifier fingerprints, unsafe acquisition identifiers and unexpected path fields. Several tests deliberately re-signed an inconsistent manifest with the synthetic trusted key to exercise independent reconstruction beyond signature checks. Replay also rejected a valid bundle under a different key. A trusted signer can create a different internally consistent bundle, so an out-of-band expected digest is needed when an exact historical snapshot is required.

## Preservation and Git

Before and after SHA-256 matched for events.sqlite3 (3C6D178565A979713D9363E9BB8753B183743734449440ABA620CEB2FA0C3E9C) and the existing proof JSON (69AB849AE4BA19884B7FAFB7905DC1A87BA3622A96F6972F91CEAE9E288D1B4C). Both are ignored. Evidence bundles are also ignored. Tests used temporary storage and synthetic keys.

The branch is prooftrail-research-v2. Phase 1B remains checkpointed as 324d30e. The Phase 1C–1E baseline was reviewed and rerun, but user.name and user.email were unset. No identity was supplied, no files were staged, and neither the Phase 1 baseline nor Phase 2 was committed. No push was performed.

Added verify/typed_claims.py, reports/bound_proof.py, replay_bundle.py, tests/test_verification_replay.py, and the Phase 2 verification and replay documents. Updated app.py, reports/proof_engine.py, ingestors/event_store.py, vault/registration.py, .gitignore, the learning guide and roadmap. Other pending changes predate Phase 2.

The trust model and compatibility mappings are documented in [Verification and replay](VERIFICATION_AND_REPLAY.md). The next roadmap phase is verifier-gated assistant and reporting integration.
