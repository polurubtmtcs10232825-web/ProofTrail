# Phase 3 verification

**PASS.** A synthetic registered transfer went through case retrieval, a live structured Gemma proposal, Python validation, the deterministic verifier, automatic signed-bundle export, and admission to the verified report section after replay.

## Test results

Windows AMD64, Python 3.15.2, and the existing pinned Phase 1A environment. No dependencies or model weights were installed for this phase.

| Check | Observed result |
| --- | --- |
| Phase 2 baseline before checkpoint | 68 passed, 1 skipped |
| Final full suite, first run | 84 passed, 1 skipped in 12.51 seconds |
| Final full suite, repeat | 84 passed, 1 skipped in 13.14 seconds |
| New automated cases | All 16 passed with mocked model responses |
| Dependency and whitespace checks | pip check and git diff --check passed |

The skip is the existing Windows symlink privilege test. The new tests cover retrieval isolation, valid and refuted claims, fabricated and foreign IDs, malformed, oversized and duplicate-key responses, timeout, connection refusal, external endpoint rejection, contradictory and ambiguous proposals, fabricated verdicts and omitted verified transfers, duplicate/failed transfer handling and four pattern families. The report test checked an eligible signed proof and rejection after evidence snapshot changes, case changes, signature changes and a wrong trusted key.

Run from the repository root:

```powershell
$py = '..\phase1a-verification\Scripts\python'
& $py --version
& $py -m pip check
& $py -m pytest -q
& $py -m pytest -q
git diff --check
```

## Separate live check

A hidden local Ollama server used the installed gemma3:4b model on a loopback port with cloud features disabled. Streamlit AppTest ran a copy of app.py against a temporary case with one synthetic successful transfer (1,230 paise INR). Early checks caught an initialization-order error in proof export and a model response that used a transaction ID in the event citation list. The gate rejected that citation; the final structured schema explicitly constrained IDs to retrieved event IDs.

The final AppTest run recorded no model error and one VERIFIED proposal. It checked that automatic signing stored a proof receipt and that the case report contained the replay-backed transfer statement. The temporary Ollama process was stopped after the check. A separate call to the report's existing PDF renderer generated valid-looking PDF bytes from synthetic section text. AppTest checked the UI preview and report pipeline. Browser download gestures and visual PDF layout were outside that check. One successful live run does not establish model reliability across questions.

## Git, artifacts and files

The previously pending Phase 1C–1E and Phase 2 implementation was reviewed and checkpointed together as **a58c0ae** on **prooftrail-research-v2**, using the configured local author. The checkpoint preserved existing source bytes, including three inherited blank lines at EOF, to avoid changing Phase 2 proof fingerprints. Phase 3 remains unstaged. Nothing was pushed.

The existing event database and historical proof retained their original hashes:

- events.sqlite3: 3C6D178565A979713D9363E9BB8753B183743734449440ABA620CEB2FA0C3E9C
- Existing report proof JSON: 69AB849AE4BA19884B7FAFB7905DC1A87BA3622A96F6972F91CEAE9E288D1B4C

Added ai_assistant/gated.py, ai_assistant/local_model.py, ai_assistant/patterns.py, reports/gated_report.py, tests/test_gated_investigation.py and the two Phase 3 documents. Updated ai_assistant/assistant.py, app.py, graphs/relationship_graph.py, README.md, DEVELOPMENT_ROADMAP.md and LEARNING_GUIDE.md.

The verifier cannot repair poor retrieval or guarantee that the model proposes every relevant claim. Omission telemetry measures a narrow set of successful transfers. Composite patterns remain investigative leads. Reports rely on the trusted local application, its proof receipts and the current case capture. See [AI investigation and reporting](AI_INVESTIGATION_AND_REPORTING.md) for configuration and details. The next roadmap milestone is controlled research evaluation.
