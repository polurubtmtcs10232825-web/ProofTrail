# Phase 1 final verification

**PASS on the tested Windows configuration.** Both application intake paths share the registration function. Synthetic service tests traced four source formats from exact case-scoped bytes through signed registration and hash verification to database events. The full suite collected 50 cases. Both final runs passed 49, skipped one and failed zero.

## Checkpoint and environment

The initial suite passed 25 and skipped one before selective staging on prooftrail-research-v2. Local checkpoint 324d30e is “Phase 1B: Canonical case identity and secure evidence storage” and follows 9176d71. The repository lacked a configured author; the checkpoint used the previously disclosed one-command Codex <codex@localhost> identity. No global settings changed. Phase 1C–1E changes remain in the working tree for review. No remote push was performed.

The existing isolated Phase 1A environment used Windows 11 AMD64 and Python 3.15.2. Run from the repository root:

```powershell
$py = '..\phase1a-verification\Scripts\python'
& $py --version
& $py -m pip check
& $py -m pytest -q -rs
& $py -m pytest -q
& $py -m pytest -q tests/test_foundation.py
git diff --check
```

pip check reported no broken requirements. Full suite times were 4.99 and 4.61 seconds. All 24 new foundation cases passed in the targeted run in 3.57 seconds. The eight original tests passed; 17 of 18 Phase 1B examples passed. Windows denied symlink creation in the remaining Phase 1B test (error 1314). Git whitespace checks passed. No fresh environment installation was performed in this milestone.

## Evidence for the verdict

| Check | Observed outcome |
| --- | --- |
| Upload and existing acquisition | The wiring test inspected both upload call sites. Service tests registered bytes and repeatedly ingested existing acquisition IDs. A separate Streamlit AppTest rendered all nine tabs in a disposable copy with a synthetic case. The sandbox blocked its local socket pair before startup; the approved local-socket run completed. Browser file-upload gestures and Ollama were not exercised. |
| Custody and byte integrity | Four-format tests verified the ledger, exact stored bytes, supplied digest, and matching event digest. A wrong intake hash, altered bytes, a missing stored original, and a missing custody record were rejected. |
| Provenance and isolation | Two independent cases and three acquisitions used identical multiline UPI data. Distinct logical rows and acquisitions retained distinct IDs, exact paise, and traceable original bytes. Wrong-case ingestion failed. Repeated ingestion preserved rows and identities. |
| Validation | Tests rejected missing columns, incomplete and extra fields, invalid or unqualified times, invalid monetary syntax, NaN and excess monetary precision. Legacy unbound events retained their original fields. A conflicting replacement was rejected. |
| Recovery | Injected failures before publication, after publication, during signing, after ledger commit and after event commit. Retrying produced one signed block and two events. SQLite abort triggers separately interrupted evidence metadata insertion and the second event insert. The original survived, the partial event batch rolled back, and both operations succeeded on retry. |
| Platform behavior | Initial testing found sandboxed Windows hard-link publication unavailable. The final Windows path uses a same-directory non-replacing rename. The alternative POSIX publication path was not executed here. |

## Preservation and file inventory

SHA-256 values matched before checkpointing and after verification:

| Existing artifact | SHA-256 |
| --- | --- |
| events.sqlite3 | 3C6D178565A979713D9363E9BB8753B183743734449440ABA620CEB2FA0C3E9C |
| reports/da7cfffa-c414-47d0-b58f-0718aa6865ad.json | 69AB849AE4BA19884B7FAFB7905DC1A87BA3622A96F6972F91CEAE9E288D1B4C |

Added vault/registration.py, tests/test_foundation.py, this report, EVIDENCE_REGISTRATION_AND_PROVENANCE.md and LEARNING_GUIDE.md under docs for the three documents. Modified app.py, ingestors/common.py, ingestors/csv_ingestors.py, ingestors/event_store.py, vault/blockchain_ledger.py, README.md and docs/DEVELOPMENT_ROADMAP.md. Existing test modules and historical signed records were preserved.

The foundation assumes a trusted local deployment. Recovery tests simulated control-flow failures and SQLite aborts; physical power loss, filesystem races and hostile database replacement were outside the tests. Registration is signed, while subsequent access and ingestion lack signed lifecycle records. Older records without the new provenance binding remain historical. The ledger has no external trust anchor. The next major phase is **Typed, Conflict-Aware Verification and Independent Evidence-Bound Replay**.
