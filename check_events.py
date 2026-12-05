import sys
from case_registry import require_case
import sqlite3

conn = sqlite3.connect("events.sqlite3")

rows = conn.execute(
    "SELECT source_type, COUNT(*) FROM events WHERE case_id=? GROUP BY source_type",
    (require_case("events.sqlite3", sys.argv[1]),)
).fetchall()

print("Events by source:")
for source, count in rows:
    print(source, ":", count)

conn.close()
