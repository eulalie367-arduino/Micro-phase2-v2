"""Deep check of persistence - investigate WAL and journal mode."""
import sqlite3
import os

DB = "C:/Users/patrick/Documents/Micro-phase2-v2/services/dashboard-service/dashboard.db"

# Check if WAL/SHM files exist
for ext in ["", "-wal", "-shm", "-journal"]:
    path = DB + ext
    exists = os.path.exists(path)
    size = os.path.getsize(path) if exists else 0
    print(f"{os.path.basename(path):30s} exists={exists} size={size}")

# Connect and check journal mode, then query
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
print(f"\nJournal mode: {mode}")

# List all commands
rows = conn.execute("SELECT id, subject, payload, status, created_at FROM commands ORDER BY id").fetchall()
print(f"\nTotal commands in DB: {len(rows)}")
for r in rows:
    print(f"  id={r['id']} subject={r['subject']} payload={r['payload']}")

conn.close()
