# Case identity and evidence storage

Each workspace keeps one cases.sqlite3 beside its application databases. The cases table holds id (UUIDv4 text primary key), name, external_ref, created_utc and description. Case creation allocates a fresh ID even when names match. Rename changes only the name. Keep this registry with the workspace during backups and restores. The shared registry assumes all participating stores live in the same trusted directory.

Create or select a case in the sidebar. The picker displays the full UUID for disambiguation. Selection controls custody registration, evidence reads and verification, event writes and reads, manual claims, proofs, retrieval, reports and graphs. The app clears cached proof and report state on a case change. The AI response lives only on the request that generated it. The ledger remains one workspace chain; whole-chain verification checks links across cases. Its generic block primitive also supports historical non-case records.

```python
from pathlib import Path
from case_registry import create_case, rename_case, legacy_rows
from vault.evidence_vault import store_evidence, verify_evidence

db = Path("synthetic/prooftrail.sqlite3")  # use an existing disposable directory
vault = db.parent / "vault"
case = create_case(db, "Training", external_ref="DEMO")
record = store_evidence(db, vault, case, "display.csv", b"fiction", "Tester", "")
rename_case(db, case, "Training review")
result = verify_evidence(db, record["evidence_id"], case, vault)
```

New objects use vault/UUID/EV-opaque-id and exclusive creation. The submitted name is display metadata. Timeline staging writes to a fixed name inside a private temporary directory. Integrity verification derives the object path independently and checks the registered path before reading. Storage checks existing ancestors and the final component for symlinks, Windows junctions and reparse attributes. A local adversary able to replace directories between inspection and open can race these checks. Protect the workspace and its ancestors with operating-system permissions. This design assumes trusted database files and a trusted operator. Case scoping provides no authentication. Display metadata remains untrusted when rendered or exported.

## Historical investigations

Earlier vault code normalized, truncated and substituted case labels. Other stores retained literal labels, while the UI retained report and proof state independently of case selection. Lost distinctions cannot be recovered from a normalized label alone.

Use legacy_rows(archive_path, "events", exact_label) or legacy_rows(archive_path, "evidence", exact_label) for explicit, read-only, per-store archival access. Inspect historical proof JSON separately and retain signed ledger bytes. Keep the archive outside the active workspace. Historical proofs may require the historical application and a disposable archive copy for replay. A historical label does not grant access to a current case. Before any future import, inventory each source and exact identifier, review the associated evidence with the examiner, and record a separate mapping with provenance and unresolved collisions. Keep ambiguous records archived until resolved. Phase 1B does not migrate historical files or upgrade their custody assurance.
