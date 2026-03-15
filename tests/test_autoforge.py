"""
Tests for AutoForge-v2 service.

Neo4j tests use a real connection to bolt://localhost:7687 (neo4j/password).
All Feature nodes are prefixed with "test_<uuid>_" to avoid collisions.

NATS and Claude API calls are mocked with unittest.mock.
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

# ---------------------------------------------------------------------------
# Helpers — skip Neo4j tests gracefully if the server is not reachable
# ---------------------------------------------------------------------------

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")


def neo4j_available() -> bool:
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        driver.verify_connectivity()
        driver.close()
        return True
    except Exception:
        return False


needs_neo4j = pytest.mark.skipif(
    not neo4j_available(),
    reason="Neo4j not reachable at bolt://localhost:7687",
)

# ---------------------------------------------------------------------------
# Import service modules
# ---------------------------------------------------------------------------

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services.autoforge.graph import FeatureGraph
from services.autoforge.models import (
    CodeChange,
    Feature,
    FeatureStatus,
    ProgressStats,
    WorkItem,
    WorkResult,
)
from services.autoforge.spec_parser import (
    _derive_features_locally,
    generate_features_from_spec,
    parse_spec,
)
from services.autoforge.worker import AutoForgeWorker


# ===========================================================================
# Fixtures
# ===========================================================================


@pytest.fixture
def test_prefix():
    """Unique prefix for this test run to avoid cross-test pollution."""
    return f"test_{uuid.uuid4().hex[:8]}_"


@pytest.fixture
def graph(test_prefix):
    """
    FeatureGraph connected to the real Neo4j instance.
    All created nodes are cleaned up after the test.
    """
    g = FeatureGraph(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    yield g, test_prefix
    # Cleanup: delete all nodes whose id starts with the prefix
    with g.driver.session() as session:
        session.run(
            "MATCH (f:Feature) WHERE f.id STARTS WITH $prefix DETACH DELETE f",
            prefix=test_prefix,
        )
    g.close()


def make_feature(prefix: str, fid: str, **kwargs) -> Feature:
    return Feature(
        id=f"{prefix}{fid}",
        name=kwargs.get("name", fid),
        category=kwargs.get("category", "test"),
        steps=kwargs.get("steps", [f"Verify {fid}"]),
        depends_on=[f"{prefix}{d}" for d in kwargs.get("depends_on", [])],
        priority=kwargs.get("priority", 0),
        status=FeatureStatus.pending,
    )


# ===========================================================================
# Model serialisation tests (no Neo4j required)
# ===========================================================================


def test_work_item_serialization():
    item = WorkItem(
        feature_id="feat_001",
        feature_name="User login",
        category="authentication",
        steps=["POST /api/auth/login returns 200", "JWT token in response"],
        context="Priority: 10",
    )
    payload = item.to_nats_payload()
    assert isinstance(payload, bytes)

    restored = WorkItem.from_nats_payload(payload)
    assert restored.feature_id == item.feature_id
    assert restored.feature_name == item.feature_name
    assert restored.steps == item.steps
    assert restored.context == item.context


def test_work_result_serialization():
    result = WorkResult(
        feature_id="feat_001",
        status=FeatureStatus.passing,
        notes="Implemented login endpoint.",
        code_changes=[
            CodeChange(file="src/auth.py", content="# auth code\n"),
            CodeChange(file="tests/test_auth.py", content="# tests\n"),
        ],
    )
    payload = result.to_nats_payload()
    restored = WorkResult.from_nats_payload(payload)

    assert restored.feature_id == result.feature_id
    assert restored.status == FeatureStatus.passing
    assert len(restored.code_changes) == 2
    assert restored.code_changes[0].file == "src/auth.py"


def test_feature_status_enum():
    for val in ("pending", "in_progress", "passing", "failing", "skipped"):
        assert FeatureStatus(val).value == val


def test_progress_stats_serialization():
    stats = ProgressStats(pending=3, in_progress=1, passing=5, failing=1, skipped=0, total=10)
    payload = stats.to_nats_payload()
    data = json.loads(payload)
    assert data["passing"] == 5
    assert data["total"] == 10


# ===========================================================================
# FeatureGraph — Neo4j tests
# ===========================================================================


@needs_neo4j
def test_create_features_and_get_ready(graph):
    g, prefix = graph

    # A has no dependencies — immediately ready
    # B depends on A — not ready yet
    # C depends on A — not ready yet
    features = [
        make_feature(prefix, "A"),
        make_feature(prefix, "B", depends_on=["A"]),
        make_feature(prefix, "C", depends_on=["A"]),
    ]
    g.create_features(features)

    ready = g.get_ready_features()
    ready_ids = {f.id for f in ready}
    assert f"{prefix}A" in ready_ids
    assert f"{prefix}B" not in ready_ids
    assert f"{prefix}C" not in ready_ids

    # Mark A as passing — B and C should now be ready
    g.mark_status(f"{prefix}A", FeatureStatus.passing.value)
    ready2 = g.get_ready_features()
    ready2_ids = {f.id for f in ready2}
    assert f"{prefix}B" in ready2_ids
    assert f"{prefix}C" in ready2_ids


@needs_neo4j
def test_dependency_chain(graph):
    """A → B → C: only A is ready initially; chain unlocks sequentially."""
    g, prefix = graph

    features = [
        make_feature(prefix, "A"),
        make_feature(prefix, "B", depends_on=["A"]),
        make_feature(prefix, "C", depends_on=["B"]),
    ]
    g.create_features(features)

    # Only A ready
    ready = {f.id for f in g.get_ready_features()}
    assert f"{prefix}A" in ready
    assert f"{prefix}B" not in ready
    assert f"{prefix}C" not in ready

    # A passes → B ready, C still blocked
    g.mark_status(f"{prefix}A", FeatureStatus.passing.value)
    ready2 = {f.id for f in g.get_ready_features()}
    assert f"{prefix}B" in ready2
    assert f"{prefix}C" not in ready2

    # B passes → C ready
    g.mark_status(f"{prefix}B", FeatureStatus.passing.value)
    ready3 = {f.id for f in g.get_ready_features()}
    assert f"{prefix}C" in ready3


@needs_neo4j
def test_stats(graph):
    g, prefix = graph

    features = [make_feature(prefix, f"F{i}") for i in range(5)]
    g.create_features(features)

    g.mark_status(f"{prefix}F0", FeatureStatus.passing.value)
    g.mark_status(f"{prefix}F1", FeatureStatus.passing.value)
    g.mark_status(f"{prefix}F2", FeatureStatus.failing.value)
    # F3, F4 remain pending

    stats = g.get_stats()
    assert stats.passing >= 2
    assert stats.failing >= 1
    assert stats.pending >= 2
    assert stats.total >= 5


@needs_neo4j
def test_get_all_features(graph):
    g, prefix = graph

    names = ["Alpha", "Beta", "Gamma"]
    features = [
        Feature(
            id=f"{prefix}feat_{n.lower()}",
            name=n,
            category="test",
            steps=[f"Verify {n}"],
            priority=i,
        )
        for i, n in enumerate(names)
    ]
    g.create_features(features)

    all_feats = g.get_all_features()
    ids = {f.id for f in all_feats}
    for f in features:
        assert f.id in ids


@needs_neo4j
def test_idempotent_create(graph):
    """Creating the same feature twice should not raise or duplicate."""
    g, prefix = graph

    f = make_feature(prefix, "X")
    g.create_features([f])
    g.create_features([f])  # second call — MERGE should be idempotent

    all_feats = g.get_all_features()
    matching = [x for x in all_feats if x.id == f.id]
    assert len(matching) == 1


@needs_neo4j
def test_mark_status_updates_notes(graph):
    g, prefix = graph

    f = make_feature(prefix, "N")
    g.create_features([f])
    g.mark_status(f.id, FeatureStatus.failing.value, notes="Build error on line 42")

    fetched = g.get_feature(f.id)
    assert fetched is not None
    assert fetched.status == FeatureStatus.failing
    assert fetched.notes == "Build error on line 42"


@needs_neo4j
def test_in_progress_not_returned_as_ready(graph):
    """A feature marked in_progress should not appear in get_ready_features."""
    g, prefix = graph

    f = make_feature(prefix, "IP")
    g.create_features([f])
    g.mark_status(f.id, FeatureStatus.in_progress.value)

    ready = {feat.id for feat in g.get_ready_features()}
    assert f.id not in ready


# ===========================================================================
# Spec parser tests (no Neo4j / Claude required)
# ===========================================================================


SAMPLE_XML_SPEC = """\
<project_specification>
  <project_name>Todo App</project_name>
  <overview>A simple task management application.</overview>
  <technology_stack>
    <backend>
      <runtime>Node.js</runtime>
    </backend>
  </technology_stack>
  <core_features>
    <authentication>
      - User registration with email/password
      - User login
    </authentication>
    <tasks>
      - Create task
      - List tasks
      - Delete task
    </tasks>
  </core_features>
  <database_schema>
    <tables>
      <users>id, email, password_hash</users>
    </tables>
  </database_schema>
</project_specification>
"""


def test_spec_parser_name():
    spec = parse_spec(SAMPLE_XML_SPEC)
    assert spec["name"] == "Todo App"


def test_spec_parser_overview():
    spec = parse_spec(SAMPLE_XML_SPEC)
    assert "task management" in spec["overview"]


def test_spec_parser_features():
    spec = parse_spec(SAMPLE_XML_SPEC)
    assert "authentication" in spec["features"]
    assert "tasks" in spec["features"]
    auth = spec["features"]["authentication"]
    assert any("registration" in item for item in auth)


def test_spec_parser_feature_count():
    spec = parse_spec(SAMPLE_XML_SPEC)
    total = sum(len(v) for v in spec["features"].values())
    assert total == 5  # 2 auth + 3 tasks


def test_derive_features_locally():
    spec = parse_spec(SAMPLE_XML_SPEC)
    features = _derive_features_locally(spec)
    assert len(features) == 5
    categories = {f.category for f in features}
    assert "authentication" in categories
    assert "tasks" in categories
    for f in features:
        assert f.status == FeatureStatus.pending
        assert len(f.steps) > 0


def test_derive_features_ids_unique():
    spec = parse_spec(SAMPLE_XML_SPEC)
    features = _derive_features_locally(spec)
    ids = [f.id for f in features]
    assert len(ids) == len(set(ids)), "Feature IDs must be unique"


def test_generate_features_falls_back_on_no_key():
    """With an empty API key, generate_features_from_spec falls back locally."""
    spec = parse_spec(SAMPLE_XML_SPEC)
    features = generate_features_from_spec(spec, api_key="")
    assert len(features) > 0
    for f in features:
        assert isinstance(f, Feature)
        assert f.id


def test_spec_parser_broken_xml():
    """Spec parser should not raise on malformed XML."""
    broken = "<project_specification><project_name>Broken"
    spec = parse_spec(broken)
    assert isinstance(spec, dict)
    assert "name" in spec


# ===========================================================================
# Worker tests — Claude API mocked
# ===========================================================================


@pytest.mark.asyncio
async def test_worker_parses_passing_result():
    """Worker produces a passing WorkResult when Claude returns valid JSON."""
    worker = AutoForgeWorker(
        nats_url="nats://localhost:4222",
        claude_api_key="test-key",
        worker_id="test-worker",
    )

    mock_response_text = json.dumps({
        "status": "passing",
        "notes": "Implemented login endpoint successfully.",
        "code_changes": [
            {"file": "src/auth.py", "content": "# auth\n"},
        ],
    })

    mock_message = MagicMock()
    mock_message.content = [MagicMock(text=mock_response_text)]

    with patch.object(worker._claude.messages, "create", return_value=mock_message):
        work_item = WorkItem(
            feature_id="feat_login",
            feature_name="User Login",
            category="authentication",
            steps=["POST /api/auth/login returns 200"],
        )
        result = await worker._implement_feature(work_item)

    assert result.feature_id == "feat_login"
    assert result.status == FeatureStatus.passing
    assert "login" in result.notes.lower()
    assert len(result.code_changes) == 1
    assert result.code_changes[0].file == "src/auth.py"


@pytest.mark.asyncio
async def test_worker_handles_failing_result():
    worker = AutoForgeWorker(
        nats_url="nats://localhost:4222",
        claude_api_key="test-key",
        worker_id="test-worker",
    )

    mock_response_text = json.dumps({
        "status": "failing",
        "notes": "Could not resolve import.",
        "code_changes": [],
    })
    mock_message = MagicMock()
    mock_message.content = [MagicMock(text=mock_response_text)]

    with patch.object(worker._claude.messages, "create", return_value=mock_message):
        work_item = WorkItem(
            feature_id="feat_broken",
            feature_name="Broken Feature",
            category="general",
            steps=["It should work"],
        )
        result = await worker._implement_feature(work_item)

    assert result.status == FeatureStatus.failing
    assert result.feature_id == "feat_broken"


@pytest.mark.asyncio
async def test_worker_handles_malformed_json():
    worker = AutoForgeWorker(
        nats_url="nats://localhost:4222",
        claude_api_key="test-key",
        worker_id="test-worker",
    )

    mock_message = MagicMock()
    mock_message.content = [MagicMock(text="This is not JSON at all")]

    with patch.object(worker._claude.messages, "create", return_value=mock_message):
        work_item = WorkItem(
            feature_id="feat_bad",
            feature_name="Bad Feature",
            category="general",
            steps=["step 1"],
        )
        result = await worker._implement_feature(work_item)

    assert result.status == FeatureStatus.failing
    assert "parse" in result.notes.lower() or "json" in result.notes.lower()


@pytest.mark.asyncio
async def test_worker_handles_api_exception():
    worker = AutoForgeWorker(
        nats_url="nats://localhost:4222",
        claude_api_key="test-key",
        worker_id="test-worker",
    )

    with patch.object(
        worker._claude.messages,
        "create",
        side_effect=Exception("Network error"),
    ):
        work_item = WorkItem(
            feature_id="feat_err",
            feature_name="Error Feature",
            category="general",
            steps=["step 1"],
        )
        result = await worker._implement_feature(work_item)

    assert result.status == FeatureStatus.failing
    assert "error" in result.notes.lower()


@pytest.mark.asyncio
async def test_worker_strips_markdown_fences():
    """Worker correctly strips ```json ... ``` fences from Claude output."""
    worker = AutoForgeWorker(
        nats_url="nats://localhost:4222",
        claude_api_key="test-key",
        worker_id="test-worker",
    )

    raw = json.dumps({
        "status": "passing",
        "notes": "Done.",
        "code_changes": [],
    })
    fenced = f"```json\n{raw}\n```"

    mock_message = MagicMock()
    mock_message.content = [MagicMock(text=fenced)]

    with patch.object(worker._claude.messages, "create", return_value=mock_message):
        work_item = WorkItem(
            feature_id="feat_fence",
            feature_name="Fenced Feature",
            category="general",
            steps=["step 1"],
        )
        result = await worker._implement_feature(work_item)

    assert result.status == FeatureStatus.passing


# ===========================================================================
# Orchestrator integration test — mocked NATS + real Neo4j
# ===========================================================================


@needs_neo4j
@pytest.mark.asyncio
async def test_orchestrator_publishes_ready_features(test_prefix):
    """
    Seed Neo4j with features and verify the orchestrator publishes the
    ready ones to autoforge.work.queue.
    """
    from services.autoforge.orchestrator import AutoForgeOrchestrator

    g = FeatureGraph(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    features = [
        make_feature(test_prefix, "OA"),                              # no deps — ready
        make_feature(test_prefix, "OB", depends_on=["OA"]),           # blocked
    ]
    g.create_features(features)

    published_subjects: list[str] = []
    published_payloads: list[bytes] = []

    # Mock NATS client
    mock_nc = AsyncMock()

    async def fake_publish(subject, payload):
        published_subjects.append(subject)
        published_payloads.append(payload)

    mock_nc.publish = fake_publish

    # We also need subscribe to not blow up
    mock_nc.subscribe = AsyncMock()

    orch = AutoForgeOrchestrator(
        nats_url="nats://localhost:4222",
        neo4j_uri=NEO4J_URI,
        neo4j_user=NEO4J_USER,
        neo4j_password=NEO4J_PASSWORD,
    )
    orch._nc = mock_nc
    orch._graph = g

    await orch._publish_ready_features()

    # Only OA should be published (OB is blocked)
    work_queue_publishes = [
        p for s, p in zip(published_subjects, published_payloads)
        if s == "autoforge.work.queue"
    ]
    assert len(work_queue_publishes) == 1
    item = WorkItem.from_nats_payload(work_queue_publishes[0])
    assert item.feature_id == f"{test_prefix}OA"

    # OA should now be in_progress
    oa = g.get_feature(f"{test_prefix}OA")
    assert oa.status == FeatureStatus.in_progress

    # Cleanup
    with g.driver.session() as session:
        session.run(
            "MATCH (f:Feature) WHERE f.id STARTS WITH $prefix DETACH DELETE f",
            prefix=test_prefix,
        )
    g.close()


@needs_neo4j
@pytest.mark.asyncio
async def test_orchestrator_result_handler_updates_graph(test_prefix):
    """
    Verify that _handle_result updates Neo4j status and publishes newly-unblocked features.
    """
    from services.autoforge.orchestrator import AutoForgeOrchestrator

    g = FeatureGraph(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    features = [
        make_feature(test_prefix, "RA"),
        make_feature(test_prefix, "RB", depends_on=["RA"]),
    ]
    g.create_features(features)

    published_subjects: list[str] = []
    published_payloads: list[bytes] = []

    mock_nc = AsyncMock()

    async def fake_publish(subject, payload):
        published_subjects.append(subject)
        published_payloads.append(payload)

    mock_nc.publish = fake_publish
    mock_nc.subscribe = AsyncMock()

    orch = AutoForgeOrchestrator(
        nats_url="nats://localhost:4222",
        neo4j_uri=NEO4J_URI,
        neo4j_user=NEO4J_USER,
        neo4j_password=NEO4J_PASSWORD,
    )
    orch._nc = mock_nc
    orch._graph = g

    # Simulate RA being dispatched already
    g.mark_status(f"{test_prefix}RA", FeatureStatus.in_progress.value)
    orch._in_flight.add(f"{test_prefix}RA")

    # Build a fake NATS message carrying a passing result for RA
    result = WorkResult(
        feature_id=f"{test_prefix}RA",
        status=FeatureStatus.passing,
        notes="Done",
    )
    mock_msg = MagicMock()
    mock_msg.data = result.to_nats_payload()

    await orch._handle_result(mock_msg)

    # RA should be passing
    ra = g.get_feature(f"{test_prefix}RA")
    assert ra.status == FeatureStatus.passing

    # RB should now be published to the work queue
    work_queue_publishes = [
        p for s, p in zip(published_subjects, published_payloads)
        if s == "autoforge.work.queue"
    ]
    assert len(work_queue_publishes) == 1
    item = WorkItem.from_nats_payload(work_queue_publishes[0])
    assert item.feature_id == f"{test_prefix}RB"

    # Cleanup
    with g.driver.session() as session:
        session.run(
            "MATCH (f:Feature) WHERE f.id STARTS WITH $prefix DETACH DELETE f",
            prefix=test_prefix,
        )
    g.close()
