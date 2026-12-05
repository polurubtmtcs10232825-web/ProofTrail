"""One registry per investigation workspace, shared by its SQLite stores."""
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _connect(store):
    conn = sqlite3.connect(Path(store).with_name("cases.sqlite3"))
    conn.execute("""CREATE TABLE IF NOT EXISTS cases (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, external_ref TEXT,
        created_utc TEXT NOT NULL, description TEXT)""")
    return conn


def create_case(store, name, external_ref=None, description=None):
    if not name.strip():
        raise ValueError("Case name required")
    identity = str(uuid.uuid4())
    with _connect(store) as conn:
        conn.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?)",
                     (identity, name.strip(), external_ref,
                      datetime.now(timezone.utc).isoformat(), description))
    return identity


def require_case(store, identity):
    if not isinstance(identity, str) or not identity:
        raise ValueError("Case identity required")
    parsed = uuid.UUID(identity)
    if parsed.version != 4 or str(parsed) != identity:
        raise ValueError("Invalid canonical case ID")
    with _connect(store) as conn:
        if not conn.execute("SELECT 1 FROM cases WHERE id=?", (identity,)).fetchone():
            raise ValueError("Unknown case identity")
    return identity


def list_cases(store):
    with _connect(store) as conn:
        return dict(conn.execute("SELECT id, name FROM cases ORDER BY name, id"))


def rename_case(store, identity, name):
    require_case(store, identity)
    if not name.strip():
        raise ValueError("Case name required")
    with _connect(store) as conn:
        conn.execute("UPDATE cases SET name=? WHERE id=?", (name.strip(), identity))


def legacy_rows(store, table, exact_label):
    """Explicit per-store archival access without opening the file for writing."""
    if table not in ("events", "evidence") or not exact_label:
        raise ValueError("Specify a legacy table and exact identifier")
    with sqlite3.connect(Path(store).resolve().as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(
            f"SELECT * FROM {table} WHERE case_id = ?", (exact_label,))]
