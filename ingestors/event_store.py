from __future__ import annotations

import sqlite3
import json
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

def save_events(db_path: Path, events: Iterable[dict], *, acquisition=None) -> int:
    init_event_db(db_path)
    events = list(events)
    for identity in {event["case_id"] for event in events}:
        require_case(db_path, identity)
    for event in events:
        if event.get("source_evidence_id") or "provenance" in event:
            if (not acquisition or event["case_id"] != acquisition["case_id"]
                    or event["source_evidence_id"] != acquisition["evidence_id"]
                    or event.get("provenance", {}).get("sha256") != acquisition["sha256"]):
                raise ValueError("Event conflicts with verified acquisition")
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
        conn.execute("""CREATE TABLE IF NOT EXISTS event_provenance
                     (event_id TEXT PRIMARY KEY, metadata TEXT NOT NULL)""")
        for event, row in zip(events, rows):
            existing = conn.execute("SELECT * FROM events WHERE event_id=?", (row[0],)).fetchone()
            metadata = json.dumps(event["provenance"], sort_keys=True) if "provenance" in event else None
            if existing:
                if existing[1] != row[1]:
                    raise ValueError("Event ID already belongs to another case")
                prior = conn.execute("SELECT metadata FROM event_provenance WHERE event_id=?",
                                     (row[0],)).fetchone()
                if existing != row or (prior[0] if prior else None) != metadata:
                    raise ValueError("Conflicting event with existing identity")
                continue
            conn.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", row)
            if metadata:
                conn.execute("INSERT INTO event_provenance VALUES (?, ?)", (row[0], metadata))
        conn.commit()
    return len(rows)

def get_events(db_path: Path, case_id: str, *, max_events=None) -> list[dict]:
    require_case(db_path, case_id)
    init_event_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("BEGIN")
        conn.row_factory = sqlite3.Row
        query = "SELECT * FROM events WHERE case_id = ? ORDER BY event_time_utc, event_id"
        params = (case_id,)
        if max_events is not None:
            query += " LIMIT ?"
            params += (max_events+1,)
        rows = conn.execute(query,params).fetchall()
        if max_events is not None and len(rows)>max_events:
            raise ValueError("Case event budget exceeded")
        events = [dict(row) for row in rows]
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='event_provenance'").fetchone():
            metadata = dict(conn.execute("""SELECT p.event_id, p.metadata FROM event_provenance p
                JOIN events e USING(event_id) WHERE e.case_id=?""", (case_id,)))
            for event in events:
                if event["event_id"] in metadata:
                    event["provenance"] = json.loads(metadata[event["event_id"]])
    return events
