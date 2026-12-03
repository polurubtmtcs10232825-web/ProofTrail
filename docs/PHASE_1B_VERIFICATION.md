# Phase 1B verification

**PASS with one platform-specific skip.** Eight original tests and seventeen new parameterized examples passed twice in aggregate. One further new example required Windows symlink creation privileges unavailable to the test process.

## Baseline and checkpoint

Branch prooftrail-research-v2 originally had only the reviewed Phase 1A and audit files pending. Eight tests passed before selective staging. Local checkpoint 9176d71 contains those ten files. Git had no default author, so the commit used the one-command identity Codex <codex@localhost>. No global Git configuration changed. Phase 1B remains unstaged.

## Change inventory

Added case_registry.py, tests/test_case_storage.py, this verification report and CASE_IDENTITY_AND_STORAGE.md. Updated vault/evidence_vault.py and vault/blockchain_ledger.py for scoped operations, ingestors/csv_ingestors.py and ingestors/event_store.py for case-specific IDs and collision protection, ai_assistant/assistant.py and reports/proof_engine.py for explicit scope, and app.py for case selection, staging and session isolation. Claim and graph lookups inherit the event-store check. Updated check_events.py, inspect_events.py and the three manual scripts to accept a case argument. Updated tests/test_ingestors.py and tests/test_evidence_vault.py to register cases while preserving assertions. Updated README and the development roadmap.

The registry, historical-label collision problem, storage layout, API examples and trust assumptions are described in [Case identity and storage](CASE_IDENTITY_AND_STORAGE.md).

## Execution

Used the separate Phase 1A environment on Windows AMD64. Commands below used its Scripts/python.exe. No dependency changes or fresh installation were required.

| Command | Final result |
| --- | --- |
| --version | Python 3.15.2 |
| -m pip check | No broken requirements |
| -m pytest --collect-only -q | 26 tests |
| -m pytest -q, twice | 25 passed, 1 skipped, 0 failed in 1.16 and 1.13 seconds |
| -m pytest -q tests/test_case_storage.py | 17 passed, 1 skipped in 0.74 seconds |
| git diff --check | Passed |

Original tests: test_create_and_verify_two_blocks, test_empty_block_is_rejected, test_modified_record_is_detected, test_sha256_is_repeatable, test_store_and_verify, test_detect_modified_file, test_timestamp_converts_indian_time_to_utc, test_all_sample_ingestors_and_timeline.

New tests: test_case_isolation (same label, rename, evidence and event isolation, wrong-case verify and event replacement rejection), test_invalid_scope (four identifiers), test_name_is_metadata (nine names, duplicate names, binary payloads, hashes and an unchanged sentinel), test_no_overwrite, test_directory_link, test_legacy_exact_scope, and test_archived_signed_records_and_proof. Only test_directory_link skipped, with Windows error 1314. The new historical-record test initially caught a syntax error in the replay edit. The error was corrected before the final runs.

## Preservation and limits

Read-only inventory found zero distinct case labels in the existing events database and CASE-001 in the existing proof. No evidence database, ledger database, vault payload or signing key was present for reconciliation. No historical mapping was inferred. Synthetic coverage verified exact per-store archival reads and preserved proof and ledger bytes, including successful historical chain verification.

Before and after SHA-256 matched for events.sqlite3 (3C6D178565A979713D9363E9BB8753B183743734449440ABA620CEB2FA0C3E9C) and the existing proof JSON (69AB849AE4BA19884B7FAFB7905DC1A87BA3622A96F6972F91CEAE9E288D1B4C). Existing application data was never used as a test fixture. The live UI, Ollama, active filesystem races and fresh-checkout setup were not exercised. Case isolation assumes a trusted workspace. No authentication or automatic historical migration is provided.

Next milestone: Phase 1C — Unified Evidence Registration and Signed Custody.
