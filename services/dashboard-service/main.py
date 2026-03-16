"""FastAPI dashboard service for Project Acropolis Phase 2."""

import logging
import json
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, validator
from typing import Optional

from starlette.requests import Request
from starlette.responses import JSONResponse

from database import init_db, get_connection, check_connection
import asyncio

from nats_client import (
    connect_nats, disconnect_nats, publish_message, is_connected,
    register_ws_client, unregister_ws_client,
)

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
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Global exception handler for 500 errors ---

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Return structured JSON for any unhandled server error."""
    logger.error("Unhandled exception on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": str(exc)},
    )


# --- Test endpoint to trigger a 500 error ---

@app.get("/api/test-error")
async def test_error():
    """Intentionally raise an unhandled error for testing purposes."""
    raise RuntimeError("Intentional test error for 500 response verification")


# --- Static files ---
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    """Serve the React SPA."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/favicon.ico")
async def favicon():
    """Serve favicon."""
    return FileResponse(str(STATIC_DIR / "favicon.ico"))


# --- Pydantic Models ---

class CommandCreate(BaseModel):
    subject: str
    payload: str
    status: Optional[str] = "pending"

    @validator("subject")
    def subject_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError("Subject is required and cannot be empty")
        return v.strip()

    @validator("payload")
    def payload_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError("Payload is required and cannot be empty")
        return v


class TelemetryCreate(BaseModel):
    subject: str
    payload: str
    source: Optional[str] = "unknown"


class DeviceCreate(BaseModel):
    name: str
    type: str
    status: Optional[str] = "offline"


class DeviceUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    status: Optional[str] = None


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

    # Connect to NATS for telemetry subscription
    nats_ok = await connect_nats()
    if nats_ok:
        logger.info("NATS telemetry subscription active")
    else:
        logger.warning("NATS not available - telemetry subscription inactive")


@app.on_event("shutdown")
async def shutdown():
    logger.info("Shutting down NATS connection...")
    await disconnect_nats()


# --- Health ---

@app.get("/api/health")
async def health():
    """Health check endpoint with database and NATS status."""
    db_connected = check_connection()
    nats_connected = is_connected()
    return {
        "status": "ok" if db_connected else "degraded",
        "database": "connected" if db_connected else "disconnected",
        "nats": "connected" if nats_connected else "disconnected",
        "timestamp": datetime.utcnow().isoformat(),
    }


# --- NATS Publish ---

class NatsPublish(BaseModel):
    subject: str
    payload: str


@app.post("/api/nats/publish")
async def nats_publish(msg: NatsPublish):
    """Publish a message to a NATS subject."""
    try:
        ok = await publish_message(msg.subject, msg.payload)
        if not ok:
            raise HTTPException(status_code=503, detail="NATS not connected")
        return {"published": True, "subject": msg.subject}
    except asyncio.TimeoutError:
        return JSONResponse(
            status_code=504,
            content={
                "error": "NATS publish timed out",
                "subject": msg.subject,
                "detail": "The NATS server did not respond within the timeout period",
            },
        )


# --- Commands CRUD ---

@app.get("/api/commands")
async def list_commands(subject: Optional[str] = None):
    """List all commands, optionally filtered by subject."""
    conn = get_connection()
    try:
        if subject:
            rows = conn.execute(
                "SELECT id, subject, payload, status, created_at FROM commands "
                "WHERE subject LIKE ? ORDER BY id DESC",
                (f"%{subject}%",),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, subject, payload, status, created_at FROM commands ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/api/commands", status_code=201)
async def create_command(cmd: CommandCreate):
    """Create a new command and publish to NATS if connected."""
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO commands (subject, payload, status) VALUES (?, ?, ?)",
            (cmd.subject, cmd.payload, cmd.status or "pending"),
        )
        conn.commit()
        command_id = cursor.lastrowid

        # Try to publish to NATS with timeout handling
        try:
            nats_ok = await publish_message(cmd.subject, cmd.payload)
            if nats_ok:
                conn.execute(
                    "UPDATE commands SET status = ? WHERE id = ?",
                    ("sent", command_id),
                )
                conn.commit()
                logger.info("Command %d published to NATS, status updated to 'sent'", command_id)
        except asyncio.TimeoutError:
            conn.execute(
                "UPDATE commands SET status = ? WHERE id = ?",
                ("timeout", command_id),
            )
            conn.commit()
            logger.warning("Command %d NATS publish timed out, status set to 'timeout'", command_id)

        row = conn.execute(
            "SELECT id, subject, payload, status, created_at FROM commands WHERE id = ?",
            (command_id,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


@app.delete("/api/commands")
async def clear_commands():
    """Delete all commands."""
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM commands")
        conn.commit()
        return {"deleted": True, "count": cursor.rowcount}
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


@app.delete("/api/telemetry")
async def clear_telemetry():
    """Delete all telemetry records."""
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM telemetry")
        conn.commit()
        return {"deleted": True, "count": cursor.rowcount}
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


@app.get("/api/devices/{device_id}")
async def get_device(device_id: int):
    """Get a single device by ID."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, name, type, status, last_seen FROM devices WHERE id = ?",
            (device_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Device not found")
        return dict(row)
    finally:
        conn.close()


@app.put("/api/devices/{device_id}")
async def update_device(device_id: int, d: DeviceUpdate):
    """Update a device's fields."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Device not found")

        updates = []
        params = []
        if d.name is not None:
            updates.append("name = ?")
            params.append(d.name)
        if d.type is not None:
            updates.append("type = ?")
            params.append(d.type)
        if d.status is not None:
            updates.append("status = ?")
            params.append(d.status)
            updates.append("last_seen = CURRENT_TIMESTAMP")

        if not updates:
            raise HTTPException(status_code=400, detail="No fields to update")

        params.append(device_id)
        conn.execute(
            f"UPDATE devices SET {', '.join(updates)} WHERE id = ?",
            params,
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, name, type, status, last_seen FROM devices WHERE id = ?",
            (device_id,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


@app.delete("/api/devices/{device_id}")
async def delete_device(device_id: int):
    """Delete a device by ID."""
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Device not found")
        return {"deleted": True, "id": device_id}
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


@app.get("/api/nats-messages")
async def list_nats_messages():
    """List all NATS messages (combined from commands and telemetry)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT 'command' AS type, subject, payload, status AS source, created_at AS timestamp
            FROM commands
            UNION ALL
            SELECT 'telemetry' AS type, subject, payload, source, timestamp
            FROM telemetry
            ORDER BY timestamp DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# --- WebSocket for real-time telemetry ---

@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    """WebSocket endpoint for real-time telemetry streaming."""
    await websocket.accept()
    register_ws_client(websocket)
    logger.info("WebSocket telemetry client connected")
    try:
        while True:
            # Keep the connection alive; read any client pings/messages
            data = await websocket.receive_text()
            # Echo back ping as pong for keepalive
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        logger.info("WebSocket telemetry client disconnected")
    except Exception as e:
        logger.warning("WebSocket error: %s", e)
    finally:
        unregister_ws_client(websocket)


# --- SPA Catch-All (must be last) ---

@app.get("/{full_path:path}")
async def spa_catch_all(full_path: str):
    """Serve the React SPA for any non-API route. Return 404 for unknown /api/ routes."""
    if full_path.startswith("api/") or full_path == "api":
        return JSONResponse(
            status_code=404,
            content={"error": "Not found", "detail": f"Endpoint /{full_path} does not exist"},
        )
    return FileResponse(str(STATIC_DIR / "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000)
