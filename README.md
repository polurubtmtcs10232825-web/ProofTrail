# ProofTrail MVP

A lightweight, offline-first digital evidence intake prototype.

## Requirements
- Python 3.11+
- Windows 11
- 4 GB RAM is sufficient for this MVP.
- No local LLM required in the first milestone.

## Setup (PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## What this first milestone does
- Accepts an evidence file upload.
- Stores a copy under `vault/<case_id>/`.
- Calculates SHA-256.
- Records file metadata in a local SQLite database.
- Re-hashes stored files to detect later changes.

## Important limitations
This is a prototype, not a validated forensic acquisition tool. A hash proves only that a file has or has not changed relative to the moment it was hashed. It does not establish that the original evidence was authentic. The vault is not yet access-controlled or cryptographically signed. Use fictional test data only.
