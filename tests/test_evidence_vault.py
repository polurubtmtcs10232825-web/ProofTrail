from pathlib import Path
from case_registry import create_case

from vault.evidence_vault import (
    init_db,
    sha256_bytes,
    store_evidence,
    list_evidence,
    verify_evidence,
)


def test_sha256_is_repeatable():
    assert sha256_bytes(b"hello") == sha256_bytes(b"hello")
    assert sha256_bytes(b"hello") != sha256_bytes(b"hello!")


def test_store_and_verify(tmp_path: Path):
    db = tmp_path / "test.sqlite3"
    case = create_case(db, "Synthetic")
    vault = tmp_path / "vault"
    init_db(db)

    result = store_evidence(
        db, vault, case, "sample.txt", b"fictional evidence",
        "Examiner", "test file"
    )
    assert len(list_evidence(db, case)) == 1
    assert verify_evidence(db, result["evidence_id"], case, vault)["status"] == "UNCHANGED"


def test_detect_modified_file(tmp_path: Path):
    db = tmp_path / "test.sqlite3"
    case = create_case(db, "Synthetic")
    vault = tmp_path / "vault"
    result = store_evidence(
        db, vault, case, "sample.txt", b"original",
        "Examiner", "test file"
    )
    path = Path(result["stored_path"])
    path.chmod(0o644)
    path.write_bytes(b"changed")
    assert verify_evidence(db, result["evidence_id"], case, vault)["status"] == "MODIFIED"
