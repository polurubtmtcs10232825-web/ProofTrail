from pathlib import Path
from case_registry import create_case
from ingestors.common import parse_timestamp
from ingestors.csv_ingestors import ingest_cdr, ingest_upi, ingest_chat, ingest_syslog
from ingestors.event_store import save_events, get_events

ROOT = Path(__file__).parents[1]

def test_timestamp_converts_indian_time_to_utc():
    result = parse_timestamp("2026-10-31 10:15:00")
    assert result.startswith("2026-10-31T04:45:00")

def test_all_sample_ingestors_and_timeline(tmp_path):
    samples = ROOT / "data" / "samples"
    case = create_case(tmp_path / "events.sqlite3", "Synthetic")
    events = []
    events += ingest_cdr(samples / "cdr.csv", case)
    events += ingest_upi(samples / "upi.csv", case)
    events += ingest_chat(ROOT / "tests" / "fixtures" / "synthetic_messages.csv", case)
    events += ingest_syslog(samples / "syslog.csv", case)
    assert len(events) == 8

    db = tmp_path / "events.sqlite3"
    assert save_events(db, events) == 8
    timeline = get_events(db, case)
    assert len(timeline) == 8
    assert timeline == sorted(timeline, key=lambda x: x["event_time_utc"])
