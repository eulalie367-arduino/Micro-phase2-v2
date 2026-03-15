"""FastAPI dashboard service for Project Acropolis Phase 2."""

import logging
import json
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from database import init_db, get_connection, check_connection

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Acropolis Dashboard API", version="1.0.0")

# CORS middleware for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Pydantic Models ---

class CommandCreate(BaseModel):
    subject: str
    payload: str
    status: Optional[str] = "pending"


class TelemetryCreate(BaseModel):
    subject: str
    payload: str
    source: Optional[str] = "unknown"


class DeviceCreate(BaseModel):
    name: str
    type: str
    status: Optional[str] = "offline"


class LogCreate(BaseModel):
    level: Optional[str] = "INFO"
    message: str


# --- Startup ---

@app.on_event("startup")
async def startup():
    logger.info("Initializing database connection...")
    init_db()
    if check_connection():
        logger.info("Database connection established successfully")
    else:
        logger.error("Failed to establish database connection")


# --- Health ---

@app.get("/api/health")
async def health():
    """Health check endpoint with database status."""
    db_connected = check_connection()
    return {
        "status": "ok" if db_connected else "degraded",
        "database": "connected" if db_connected else "disconnected",
        "timestamp": datetime.utcnow().isoformat(),
    }


# --- Commands CRUD ---

@app.get("/api/commands")
async def list_commands():
    """List all commands."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, subject, payload, status, created_at FROM commands ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/api/commands", status_code=201)
async def create_command(cmd: CommandCreate):
    """Create a new command."""
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO commands (subject, payload, status) VALUES (?, ?, ?)",
            (cmd.subject, cmd.payload, cmd.status or "pending"),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, subject, payload, status, created_at FROM commands WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


@app.delete("/api/commands/{command_id}")
async def delete_command(command_id: int):
    """Delete a command by ID."""
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM commands WHERE id = ?", (command_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Command not found")
        return {"deleted": True, "id": command_id}
    finally:
        conn.close()


# --- Telemetry CRUD ---

@app.get("/api/telemetry")
async def list_telemetry():
    """List all telemetry records."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, subject, payload, source, timestamp FROM telemetry ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/api/telemetry", status_code=201)
async def create_telemetry(t: TelemetryCreate):
    """Create a new telemetry record."""
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO telemetry (subject, payload, source) VALUES (?, ?, ?)",
            (t.subject, t.payload, t.source or "unknown"),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, subject, payload, source, timestamp FROM telemetry WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


# --- Devices CRUD ---

@app.get("/api/devices")
async def list_devices():
    """List all devices."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, type, status, last_seen FROM devices ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/api/devices", status_code=201)
async def create_device(d: DeviceCreate):
    """Create a new device."""
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO devices (name, type, status) VALUES (?, ?, ?)",
            (d.name, d.type, d.status or "offline"),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, name, type, status, last_seen FROM devices WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


# --- Logs CRUD ---

@app.get("/api/logs")
async def list_logs():
    """List all logs."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, level, message, timestamp FROM logs ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/api/logs", status_code=201)
async def create_log(log: LogCreate):
    """Create a new log entry."""
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO logs (level, message) VALUES (?, ?)",
            (log.level or "INFO", log.message),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, level, message, timestamp FROM logs WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000)
