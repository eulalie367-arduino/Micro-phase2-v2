"""Check telemetry records in SQLite database."""
import sqlite3
import sys

conn = sqlite3.connect("services/dashboard-service/dashboard.db")
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT * FROM telemetry").fetchall()
for r in rows:
    sys.stdout.write(str(dict(r)) + "\n")
conn.close()
sys.stdout.write(f"Total records: {len(rows)}\n")
