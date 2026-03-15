"""
Pydantic models for AutoForge-v2 service.
"""
from __future__ import annotations

import json
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class FeatureStatus(str, Enum):
    pending = "pending"
    in_progress = "in_progress"
    passing = "passing"
    failing = "failing"
    skipped = "skipped"


class Feature(BaseModel):
    id: str
    name: str
    category: str = "general"
    steps: List[str] = Field(default_factory=list)
    depends_on: List[str] = Field(default_factory=list)
    status: FeatureStatus = FeatureStatus.pending
    priority: int = 0
    notes: str = ""

    def to_nats_payload(self) -> bytes:
        return json.dumps(self.dict(), default=str).encode()

    @classmethod
    def from_nats_payload(cls, data: bytes) -> "Feature":
        return cls(**json.loads(data.decode()))


class CodeChange(BaseModel):
    file: str
    content: str


class WorkItem(BaseModel):
    """Published to autoforge.work.queue — consumed by workers."""
    feature_id: str
    feature_name: str
    category: str = "general"
    steps: List[str]
    context: str = ""

    def to_nats_payload(self) -> bytes:
        return json.dumps(self.dict(), default=str).encode()

    @classmethod
    def from_nats_payload(cls, data: bytes) -> "WorkItem":
        return cls(**json.loads(data.decode()))


class WorkResult(BaseModel):
    """Published to autoforge.results — consumed by orchestrator."""
    feature_id: str
    status: FeatureStatus  # passing | failing
    notes: str = ""
    code_changes: List[CodeChange] = Field(default_factory=list)

    def to_nats_payload(self) -> bytes:
        return json.dumps(self.dict(), default=str).encode()

    @classmethod
    def from_nats_payload(cls, data: bytes) -> "WorkResult":
        return cls(**json.loads(data.decode()))


class ProgressStats(BaseModel):
    """Published to autoforge.progress every 10s."""
    pending: int = 0
    in_progress: int = 0
    passing: int = 0
    failing: int = 0
    skipped: int = 0
    total: int = 0

    def to_nats_payload(self) -> bytes:
        return json.dumps(self.dict(), default=str).encode()
