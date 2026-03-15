import sqlite3
conn = sqlite3.connect("services/dashboard-service/dashboard.db")
conn.execute("DELETE FROM telemetry")
conn.commit()
count = conn.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0]
conn.close()
