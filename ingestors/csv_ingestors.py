from __future__ import annotations

import csv
import json
from pathlib import Path

from .common import parse_timestamp, make_event_id

def _read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def ingest_cdr(path: Path, case_id: str) -> list[dict]:
    events = []
    for row_no, row in enumerate(_read_csv(path), start=2):
        original = row["timestamp"]
        events.append({
            "event_id": make_event_id(f"{case_id}|{path.name}", row_no, "CALL"),
            "case_id": case_id, "source_type": "CDR",
            "source_filename": path.name, "source_row": row_no,
            "event_time_utc": parse_timestamp(original),
            "original_timestamp": original, "event_type": "CALL",
            "actor": row.get("caller"), "target": row.get("receiver"),
            "amount": None, "message": f"Call duration: {row.get('duration_seconds', '')} seconds",
            "details_json": json.dumps(row, ensure_ascii=False),
        })
    return events

def ingest_upi(path: Path, case_id: str) -> list[dict]:
    events = []
    for row_no, row in enumerate(_read_csv(path), start=2):
        original = row["timestamp"]
        events.append({
            "event_id": make_event_id(f"{case_id}|{path.name}", row_no, "TRANSFER"),
            "case_id": case_id, "source_type": "UPI",
            "source_filename": path.name, "source_row": row_no,
            "event_time_utc": parse_timestamp(original),
            "original_timestamp": original, "event_type": "TRANSFER",
            "actor": row.get("sender"), "target": row.get("receiver"),
            "amount": float(row["amount"]), "message": row.get("note", ""),
            "details_json": json.dumps(row, ensure_ascii=False),
        })
    return events

def ingest_chat(path: Path, case_id: str) -> list[dict]:
    events = []
    for row_no, row in enumerate(_read_csv(path), start=2):
        original = row["timestamp"]
        events.append({
            "event_id": make_event_id(f"{case_id}|{path.name}", row_no, "MESSAGE"),
            "case_id": case_id, "source_type": "CHAT",
            "source_filename": path.name, "source_row": row_no,
            "event_time_utc": parse_timestamp(original),
            "original_timestamp": original, "event_type": "MESSAGE",
            "actor": row.get("sender"), "target": row.get("receiver"),
            "amount": None, "message": row.get("message", ""),
            "details_json": json.dumps(row, ensure_ascii=False),
        })
    return events

def ingest_syslog(path: Path, case_id: str) -> list[dict]:
    events = []
    for row_no, row in enumerate(_read_csv(path), start=2):
        original = row["timestamp"]
        events.append({
            "event_id": make_event_id(f"{case_id}|{path.name}", row_no, "SYSTEM"),
            "case_id": case_id, "source_type": "SYSLOG",
            "source_filename": path.name, "source_row": row_no,
            "event_time_utc": parse_timestamp(original),
            "original_timestamp": original, "event_type": row.get("event_type", "SYSTEM"),
            "actor": row.get("user"), "target": row.get("ip"),
            "amount": None, "message": row.get("description", ""),
            "details_json": json.dumps(row, ensure_ascii=False),
        })
    return events
