# Phase 1A verification

**PASS — 3 December 2026.** All eight original automated tests passed twice in a newly created virtual environment on Windows 11 build 26200, AMD64, CPython 3.15.2 and pip 26.2.2. No PYTHONPATH was set. Verification used the current working tree, not a fresh Git checkout.

## Baseline and corrections

The earlier audit at fa543f9 recorded a pytest collection error because the ledger imports cryptography and requirements omitted it. With cryptography supplied separately, seven tests passed and the combined ingestion test failed opening the absent chat.csv. Default discovery could also import three executable root demonstration scripts.

| Changed file | Purpose |
| --- | --- |
| requirements.txt | Pin runtime imports and the Windows timezone data dependency. Cryptography was the only newly required direct library. |
| requirements-dev.txt | Include runtime requirements and pin pytest. |
| requirements-win-py315.lock | Pin every package in the verified runtime and test environment. Sorted pip freeze matched the lock exactly. |
| pytest.ini | Restrict default discovery to tests/. |
| tests/fixtures/synthetic_messages.csv and tests/test_ingestors.py | Supply two fictional timestamp/sender/receiver/message records and change only the fixture path. Existing assertions and sensitive-file ignore rules are preserved. |
| README.md | Document installation, separate demonstrations, signing, Ollama, and handling of case data. |
| docs/DEVELOPMENT_ROADMAP.md and this report | Record progress and verification evidence. |

## Environment and execution

The available repository interpreter was 3.15.2. No 3.12 or 3.13 executable was found in the inspected user installation locations or command lookup. Direct versions were Streamlit 1.68.0, tzdata 2026.6, ReportLab 5.1.3, NetworkX 3.7, PyVis 0.3.2, cryptography 51.0.0 and pytest 8.4.2. See the lock for every transitive version. The first sandboxed install could not resolve Streamlit. Repeating the constrained installation with package-index access succeeded.

PowerShell commands used from the repository root, with the interpreter path abbreviated below:

```powershell
.\.venv\Scripts\python -m venv ..\phase1a-verification
$py = '..\phase1a-verification\Scripts\python'
& $py -m pip install --disable-pip-version-check --retries 0 -c requirements-win-py315.lock -r requirements-dev.txt
& $py --version
& $py -m pip --version
& $py -m pip check
Compare-Object (Get-Content requirements-win-py315.lock | Sort-Object) (& $py -m pip freeze | Sort-Object)
& $py -m pytest --collect-only -q
& $py -m pytest -v
& $py -m pytest -q
```

pip check reported no broken requirements. Default collection found exactly three ledger tests, three vault tests and two ingestion tests in 4.41 seconds. The verbose run passed all eight in 0.28 seconds. The repeat passed all eight in 0.24 seconds. No additional tests were added. Source inspection confirmed that tests use synthetic samples, ephemeral keys and pytest temporary storage. No manual script, service, or model was invoked.

## Preservation and limits

Git inventory included tracked files, the two pre-existing untracked audit documents, and ignored files. SHA-256 hashes before setup and after both runs matched for events.sqlite3 (3C6D178565A979713D9363E9BB8753B183743734449440ABA620CEB2FA0C3E9C) and the existing reports/da7cfffa-c414-47d0-b58f-0718aa6865ad.json (69AB849AE4BA19884B7FAFB7905DC1A87BA3622A96F6972F91CEAE9E288D1B4C). No existing vault payloads or signing identities were found. The original .venv was used only as the environment creation interpreter. The branch remained prooftrail-research-v2. Changes were left unstaged.

Verification covers the eight automated tests on one Windows/Python combination. The lock fixes versions and does not archive wheels or pin their hashes. Live UI, Ollama, and production forensic behavior remain unvalidated. The next milestone is **Phase 1B — canonical case identity and safe evidence storage**.
