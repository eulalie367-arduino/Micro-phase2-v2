"""Check that RESTART_TEST_12345 data persists in the SQLite database file."""
import sqlite3
import sys

DB = "C:/Users/patrick/Documents/Micro-phase2-v2/services/dashboard-service/dashboard.db"

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
rows = conn.execute(
    "SELECT id, subject, payload, status, created_at FROM commands WHERE payload LIKE '%RESTART_TEST_12345%'"
).fetchall()
conn.close()

if rows:
    for r in rows:
        print(dict(r))
    print("PERSISTENCE CHECK: PASS")
    sys.exit(0)
else:
    print("PERSISTENCE CHECK: FAIL - data not found in database file")
    sys.exit(1)
