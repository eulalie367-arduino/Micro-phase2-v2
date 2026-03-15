"""
Pydantic models for the Task Graph Engine.
Compatible with Pydantic v1 and v2.
"""

from __future__ import annotations

import json
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


class DAGStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


def _to_payload(obj) -> bytes:
    return json.dumps(obj.dict(), default=str).encode()


def _from_payload(cls, data: bytes):
    return cls(**json.loads(data.decode()))


class Task(BaseModel):
    id: str
    dag_id: str = ""
    name: str = ""
    status: TaskStatus = TaskStatus.PENDING
    priority: int = 10
    timeout: int = 300
    retry_count: int = 0
    max_retries: int = 0
    resource_requirements: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    depends_on: List[str] = Field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    error: Optional[str] = None
    context: Dict[str, Any] = Field(default_factory=dict)

    def to_nats_payload(self) -> bytes:
        return _to_payload(self)

    @classmethod
    def from_nats_payload(cls, data: bytes) -> Task:
        return _from_payload(cls, data)

    class Config:
        use_enum_values = True


class DAG(BaseModel):
    id: str
    name: str = ""
    status: DAGStatus = DAGStatus.PENDING
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    max_concurrency: int = 0
    fail_fast: bool = True

    def to_nats_payload(self) -> bytes:
        return _to_payload(self)

    @classmethod
    def from_nats_payload(cls, data: bytes) -> DAG:
        return _from_payload(cls, data)

    class Config:
        use_enum_values = True


class WorkItem(BaseModel):
    task_id: str
    dag_id: str
    name: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)

    def to_nats_payload(self) -> bytes:
        return _to_payload(self)

    @classmethod
    def from_nats_payload(cls, data: bytes) -> WorkItem:
        return _from_payload(cls, data)


class TaskResult(BaseModel):
    task_id: str
    dag_id: str
    status: TaskStatus
    error: Optional[str] = None
    context_updates: Dict[str, Any] = Field(default_factory=dict)
    duration: float = 0.0

    def to_nats_payload(self) -> bytes:
        return _to_payload(self)

    @classmethod
    def from_nats_payload(cls, data: bytes) -> TaskResult:
        return _from_payload(cls, data)

    class Config:
        use_enum_values = True


class DAGProgress(BaseModel):
    dag_id: str
    total: int = 0
    pending: int = 0
    queued: int = 0
    running: int = 0
    completed: int = 0
    failed: int = 0
    timed_out: int = 0
    cancelled: int = 0
    skipped: int = 0
    percent_complete: float = 0.0
    critical_path_estimate: Optional[float] = None

    def to_nats_payload(self) -> bytes:
        return _to_payload(self)

    @classmethod
    def from_nats_payload(cls, data: bytes) -> DAGProgress:
        return _from_payload(cls, data)
