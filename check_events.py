import sqlite3

conn = sqlite3.connect("events.sqlite3")

rows = conn.execute(
    "SELECT source_type, COUNT(*) FROM events GROUP BY source_type"
).fetchall()

print("Events by source:")
for source, count in rows:
    print(source, ":", count)

conn.close()
