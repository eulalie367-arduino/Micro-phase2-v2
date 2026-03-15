"""Test script to verify data persistence in SQLite."""
import sqlite3

DB_PATH = "C:/Users/patrick/Documents/Micro-phase2-v2/services/dashboard-service/dashboard.db"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = conn.execute(
    "SELECT * FROM commands WHERE payload LIKE '%RESTART_TEST_12345%'"
).fetchall()

print("Found rows: " + str(len(rows)))
for r in rows:
    print("  id=" + str(r["id"]) + " subject=" + r["subject"] + " payload=" + r["payload"])

conn.close()
