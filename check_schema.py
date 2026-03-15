"""Utility script to query SQLite database directly."""
import sqlite3
import sys

DB_PATH = "services/dashboard-service/dashboard.db"


def query(sql, params=None):
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    if params:
        rows = c.execute(sql, params).fetchall()
    else:
        rows = c.execute(sql).fetchall()
    for r in rows:
        print(dict(r))
    c.close()


if __name__ == "__main__":
    sql = sys.argv[1] if len(sys.argv) > 1 else "SELECT * FROM commands"
    query(sql)
