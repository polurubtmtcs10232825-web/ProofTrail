from __future__ import annotations

import sqlite3
from case_registry import require_case
from pathlib import Path
from typing import Iterable

EVENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_evidence_id TEXT,
    source_filename TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    event_time_utc TEXT NOT NULL,
    original_timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor TEXT,
    target TEXT,
    amount REAL,
    message TEXT,
    details_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_case_time
ON events(case_id, event_time_utc);
"""

def init_event_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(EVENT_SCHEMA)
        conn.commit()

def save_events(db_path: Path, events: Iterable[dict]) -> int:
    init_event_db(db_path)
    events = list(events)
    for identity in {event["case_id"] for event in events}:
        require_case(db_path, identity)
    rows = [
        (
            e["event_id"], e["case_id"], e["source_type"],
            e.get("source_evidence_id"), e["source_filename"],
            e["source_row"], e["event_time_utc"],
            e["original_timestamp"], e["event_type"],
            e.get("actor"), e.get("target"), e.get("amount"),
            e.get("message"), e.get("details_json"),
        )
        for e in events
    ]
    with sqlite3.connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        owners = {}
        for event_id, identity, *_ in rows:
            if owners.setdefault(event_id, identity) != identity or conn.execute(
                "SELECT 1 FROM events WHERE event_id=? AND case_id<>?", (event_id, identity)
            ).fetchone():
                raise ValueError("Event ID already belongs to another case")
        conn.executemany(
            """INSERT OR REPLACE INTO events (
                event_id, case_id, source_type, source_evidence_id,
                source_filename, source_row, event_time_utc,
                original_timestamp, event_type, actor, target,
                amount, message, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )
        conn.commit()
    return len(rows)

def get_events(db_path: Path, case_id: str) -> list[dict]:
    require_case(db_path, case_id)
    init_event_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """SELECT * FROM events WHERE case_id = ?
               ORDER BY event_time_utc, event_id""",
            (case_id,),
        ).fetchall()
    return [dict(row) for row in rows]
