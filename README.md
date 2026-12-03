# ProofTrail MVP

ProofTrail is an offline-first digital forensic investigation prototype. It stores uploaded bytes and their SHA-256 digest, ingests CSV records into a timeline, and supports manual claim verification and proof replay. The assistant proposes typed claims to the deterministic verifier and keeps its narrative separate from replay-backed findings. See [the repository audit](docs/REPOSITORY_AUDIT.md) for its verification boundaries.

## Windows PowerShell setup

The automated baseline targets 64-bit CPython 3.15.2 on Windows. Use a new environment directory outside the checkout. From the repository root, supply the path to that interpreter if the Windows Python alias is unavailable.

```powershell
$basePython = "$env:LOCALAPPDATA\Python\pythoncore-3.15-64\python.exe"
& $basePython --version
& $basePython -m venv ..\prooftrail-env
..\prooftrail-env\Scripts\Activate.ps1
python -m pip install -c requirements-win-py315.lock -r requirements-dev.txt
python -m pip check
python -m pytest --collect-only -q
python -m pytest -v
```

For runtime alone, use the same install command with `requirements.txt`. The lock pins the runtime and test dependency graph for the tested platform. If activation is unavailable, invoke the environment’s Scripts\python.exe directly. Use `python -m streamlit run app.py` in a disposable synthetic checkout to launch the UI.

## Manual workflows

Default pytest discovery targets the automated suite in `tests/`. The root demonstration scripts execute immediately and use repository-local case state. In a separate disposable checkout containing only synthetic inputs, initialize the application and ingest the fictional sample data first. Set $caseId to the selected case UUID shown in the sidebar. Run the demonstrations individually as needed.

```powershell
python test_claim_verifier_manual.py $caseId
python test_proof_engine_manual.py $caseId
python test_ai_assistant_manual.py $caseId
```

The proof demonstration writes JSON. For generated AI summaries, separately install and start Ollama and provision the configured model (default gemma3:4b). The default generation endpoint is localhost:11434. The automated suite requires neither Ollama nor a model.

## Evidence and signing

For signed upload registration, configure a private password of at least 12 characters under `prooftrail_key_password` in the ignored `.streamlit/secrets.toml`. The application creates or opens its encrypted Ed25519 key in `vault/keys/`. Preserve the key and secret securely. Both upload paths use the same signed registration service. In the timeline, choose an existing registered acquisition to verify and ingest its preserved bytes. Supply the source timezone for timestamps without offsets. Keep the operation UUID when retrying an interrupted upload.

Use fictional evidence during development. Keep case databases, vault payloads, private chat exports, keys, secrets, and generated reports outside version control. Git ignore rules do not provide access control. SHA-256 checks detect changes relative to intake. Original authenticity and independent evidence-bound replay remain research limitations. Case scoping assumes trusted local workspace access.

See [case identity and storage](docs/CASE_IDENTITY_AND_STORAGE.md) for registry, vault and historical-data access.

For a worked fictional transfer and ten viva questions, read the [learning guide](docs/LEARNING_GUIDE.md). The [registration protocol](docs/EVIDENCE_REGISTRATION_AND_PROVENANCE.md) describes recovery states and the [final verification report](docs/PHASE_1_FINAL_VERIFICATION.md) records the tested boundaries.

## Verifier-gated investigation

Use the AI tab with an installed local Ollama model and a configured signing password. Verified assistant claims produce portable proof bundles. The report replays these proofs against trusted in-session receipts and separates verified facts from narrative, investigative leads, and reviewer notes. See [AI investigation and reporting](docs/AI_INVESTIGATION_AND_REPORTING.md).
