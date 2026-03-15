"""Check devices table in SQLite database."""
import sqlite3

conn = sqlite3.connect("services/dashboard-service/dashboard.db")
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT * FROM devices").fetchall()
for r in rows:
    print(dict(r))
conn.close()
