import sys
from pathlib import Path
from ingestors.event_store import get_events

events = get_events(Path("events.sqlite3"), sys.argv[1])

print("\n--- STORED EVENT DETAILS ---")

for event in events:
    print("\nEvent ID:", event["event_id"])
    print("Source:", event["source_type"])
    print("Type:", event["event_type"])
    print("Time:", event["event_time_utc"])
    print("Actor:", event["actor"])
    print("Target:", event["target"])
    print("Amount:", event["amount"])
    print("Message:", event["message"])
    print("Evidence ID:", event["source_evidence_id"])
