"""
SQLite-backed registry of ATECC608B device public keys.
Stores DER-encoded EC public keys keyed by device_id.
"""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "key_registry.db"


def _conn(path=DB_PATH):
    c = sqlite3.connect(path)
    c.execute("""
        CREATE TABLE IF NOT EXISTS device_keys (
            device_id   TEXT PRIMARY KEY,
            public_key  BLOB NOT NULL,
            registered  TEXT DEFAULT (datetime('now'))
        )
    """)
    c.commit()
    return c


def register_key(device_id: str, public_key_der: bytes, db_path=DB_PATH):
    with _conn(db_path) as c:
        c.execute(
            "INSERT OR REPLACE INTO device_keys (device_id, public_key) VALUES (?, ?)",
            (device_id, public_key_der)
        )


def get_key(device_id: str, db_path=DB_PATH) -> bytes | None:
    with _conn(db_path) as c:
        row = c.execute(
            "SELECT public_key FROM device_keys WHERE device_id = ?", (device_id,)
        ).fetchone()
    return row[0] if row else None


def list_devices(db_path=DB_PATH) -> list[str]:
    with _conn(db_path) as c:
        rows = c.execute("SELECT device_id FROM device_keys").fetchall()
    return [r[0] for r in rows]
