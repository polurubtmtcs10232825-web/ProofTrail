from __future__ import annotations

import hashlib
import os
import re
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_case_id(case_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", case_id.strip())
    if not cleaned:
        raise ValueError("Case ID must contain at least one valid character.")
    return cleaned[:80]


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence (
                evidence_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                received_by TEXT NOT NULL,
                received_at_utc TEXT NOT NULL,
                description TEXT NOT NULL
            )
            """
        )
        conn.commit()


def store_evidence(
    db_path: Path,
    vault_dir: Path,
    case_id: str,
    filename: str,
    content: bytes,
    received_by: str,
    description: str,
) -> dict:
    init_db(db_path)
    clean_case = safe_case_id(case_id)
    evidence_id = "EV-" + uuid.uuid4().hex[:12].upper()
    # Keep only the filename, never trust a client-supplied directory path.
    clean_name = Path(filename).name
    if not clean_name:
        raise ValueError("Invalid filename.")

    case_dir = vault_dir / clean_case
    case_dir.mkdir(parents=True, exist_ok=True)
    destination = case_dir / f"{evidence_id}_{clean_name}"

    digest = sha256_bytes(content)
    with destination.open("xb") as handle:
        handle.write(content)

    # Best-effort read-only flag on Windows; permissions are not a security boundary.
    try:
        destination.chmod(0o444)
    except OSError:
        pass

    received_at = datetime.now(timezone.utc).isoformat()
    try:
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO evidence (
                    evidence_id, case_id, filename, stored_path, size_bytes,
                    sha256, received_by, received_at_utc, description
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id, clean_case, clean_name, str(destination.resolve()),
                    len(content), digest, received_by.strip() or "Unspecified",
                    received_at, description.strip(),
                ),
            )
            conn.commit()
    except Exception:
        # Avoid leaving an unregistered file if database insertion fails.
        try:
            destination.chmod(0o644)
            destination.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    return {
        "evidence_id": evidence_id,
        "sha256": digest,
        "stored_path": str(destination.resolve()),
    }


def list_evidence(db_path: Path, case_id: str | None = None) -> list[dict]:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        if case_id:
            rows = conn.execute(
                "SELECT * FROM evidence WHERE case_id = ? ORDER BY received_at_utc DESC",
                (safe_case_id(case_id),),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM evidence ORDER BY received_at_utc DESC"
            ).fetchall()
    return [dict(row) for row in rows]


def verify_evidence(db_path: Path, evidence_id: str) -> dict:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM evidence WHERE evidence_id = ?", (evidence_id,)
        ).fetchone()

    if row is None:
        raise ValueError("Evidence ID was not found.")

    path = Path(row["stored_path"])
    expected = row["sha256"]

    if not path.is_file():
        return {
            "status": "MISSING",
            "expected_sha256": expected,
            "actual_sha256": None,
        }

    actual = sha256_file(path)
    return {
        "status": "UNCHANGED" if actual == expected else "MODIFIED",
        "expected_sha256": expected,
        "actual_sha256": actual,
    }
