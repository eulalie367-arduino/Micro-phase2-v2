"""
Tests for the Task Graph Engine — models, graph operations, templates, and GH Actions bridge.
Neo4j tests require a running instance at bolt://localhost:7687 (neo4j/password).
"""

import json
import os
import sys
import uuid

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parents[1] / "services" / "task-graph-engine"))

from models import (
    DAG, DAGProgress, DAGStatus, Task, TaskResult, TaskStatus, WorkItem,
)

# ── Neo4j availability check ─────────────────────────────────────────────────

def neo4j_available():
    try:
        from neo4j import GraphDatabase
        d = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password"))
        d.verify_connectivity()
        d.close()
        return True
    except Exception:
        return False

needs_neo4j = pytest.mark.skipif(not neo4j_available(), reason="Neo4j not available")


@pytest.fixture
def prefix():
    return f"test_{uuid.uuid4().hex[:8]}_"


@pytest.fixture
def graph(prefix):
    from graph import TaskGraph
    g = TaskGraph("bolt://localhost:7687", "neo4j", "password", prefix=prefix)
    yield g
    g.delete_all()
    g.close()


# ── Model serialization ──────────────────────────────────────────────────────

def test_task_serialization():
    t = Task(id="t1", dag_id="d1", name="Test Task", priority=5, depends_on=["t0"])
    raw = t.to_nats_payload()
    t2 = Task.from_nats_payload(raw)
    assert t2.id == "t1"
    assert t2.depends_on == ["t0"]
    assert t2.priority == 5


def test_dag_serialization():
    d = DAG(id="d1", name="Test DAG", max_concurrency=4, fail_fast=False)
    raw = d.to_nats_payload()
    d2 = DAG.from_nats_payload(raw)
    assert d2.id == "d1"
    assert d2.max_concurrency == 4
    assert d2.fail_fast is False


def test_work_item_serialization():
    w = WorkItem(task_id="t1", dag_id="d1", name="test", metadata={"key": "val"})
    raw = w.to_nats_payload()
    w2 = WorkItem.from_nats_payload(raw)
    assert w2.task_id == "t1"
    assert w2.metadata == {"key": "val"}


def test_task_result_serialization():
    r = TaskResult(task_id="t1", dag_id="d1", status=TaskStatus.COMPLETED,
                   context_updates={"output": 42}, duration=1.5)
    raw = r.to_nats_payload()
    r2 = TaskResult.from_nats_payload(raw)
    assert r2.status == TaskStatus.COMPLETED
    assert r2.context_updates == {"output": 42}


def test_dag_progress_serialization():
    p = DAGProgress(dag_id="d1", total=10, completed=7, percent_complete=70.0)
    raw = p.to_nats_payload()
    p2 = DAGProgress.from_nats_payload(raw)
    assert p2.percent_complete == 70.0


def test_task_status_enum():
    for s in ("pending", "queued", "running", "completed", "failed", "timed_out", "cancelled", "skipped"):
        assert TaskStatus(s).value == s


# ── Neo4j graph operations ───────────────────────────────────────────────────

@needs_neo4j
def test_create_dag(graph):
    dag = DAG(id="test-dag", name="Test DAG")
    graph.create_dag(dag)
    fetched = graph.get_dag("test-dag")
    assert fetched is not None
    assert fetched.name == "Test DAG"


@needs_neo4j
def test_create_task_and_get(graph):
    dag = DAG(id="d1", name="D1")
    graph.create_dag(dag)
    task = Task(id="t1", dag_id="d1", name="Task 1", priority=5)
    graph.create_task(task)
    fetched = graph.get_task("t1")
    assert fetched is not None
    assert fetched.name == "Task 1"
    assert fetched.priority == 5


@needs_neo4j
def test_dependencies(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1", name="A"),
        Task(id="b", dag_id="d1", name="B", depends_on=["a"]),
        Task(id="c", dag_id="d1", name="C", depends_on=["b"]),
    ])
    c = graph.get_task("c")
    assert "b" in c.depends_on


@needs_neo4j
def test_ready_tasks(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1"),
        Task(id="b", dag_id="d1", depends_on=["a"]),
        Task(id="c", dag_id="d1"),
    ])
    ready = graph.get_ready_tasks("d1")
    ready_ids = {t.id for t in ready}
    assert "a" in ready_ids
    assert "c" in ready_ids
    assert "b" not in ready_ids


@needs_neo4j
def test_ready_after_completion(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1"),
        Task(id="b", dag_id="d1", depends_on=["a"]),
    ])
    graph.update_task_status("a", TaskStatus.COMPLETED)
    ready = graph.get_ready_tasks("d1")
    assert any(t.id == "b" for t in ready)


@needs_neo4j
def test_topological_sort(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1"),
        Task(id="b", dag_id="d1", depends_on=["a"]),
        Task(id="c", dag_id="d1", depends_on=["a"]),
        Task(id="d", dag_id="d1", depends_on=["b", "c"]),
    ])
    order = graph.topological_sort("d1")
    assert order.index("a") < order.index("b")
    assert order.index("a") < order.index("c")
    assert order.index("b") < order.index("d")
    assert order.index("c") < order.index("d")


@needs_neo4j
def test_cycle_detection(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    # Create tasks first without deps, then manually add a cycle
    graph.create_tasks([
        Task(id="a", dag_id="d1", depends_on=["c"]),
        Task(id="b", dag_id="d1", depends_on=["a"]),
        Task(id="c", dag_id="d1", depends_on=["b"]),
    ])
    assert graph.has_cycle("d1") is True


@needs_neo4j
def test_no_cycle(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1"),
        Task(id="b", dag_id="d1", depends_on=["a"]),
    ])
    assert graph.has_cycle("d1") is False


@needs_neo4j
def test_validate_dag_missing_dep(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    declared = [Task(id="a", dag_id="d1", depends_on=["nonexistent"])]
    graph.create_tasks(declared)
    errors = graph.validate_dag("d1", declared_tasks=declared)
    assert any("nonexistent" in e for e in errors)


@needs_neo4j
def test_cancel_downstream(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1"),
        Task(id="b", dag_id="d1", depends_on=["a"]),
        Task(id="c", dag_id="d1", depends_on=["b"]),
        Task(id="d", dag_id="d1"),  # independent
    ])
    cancelled = graph.cancel_downstream("a")
    assert "b" in cancelled
    assert "c" in cancelled
    assert "d" not in cancelled
    b = graph.get_task("b")
    assert b.status == TaskStatus.CANCELLED


@needs_neo4j
def test_progress(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1"),
        Task(id="b", dag_id="d1"),
        Task(id="c", dag_id="d1"),
    ])
    graph.update_task_status("a", TaskStatus.COMPLETED)
    graph.update_task_status("b", TaskStatus.FAILED)
    progress = graph.get_progress("d1")
    assert progress.total == 3
    assert progress.completed == 1
    assert progress.failed == 1
    assert progress.pending == 1
    assert progress.percent_complete == pytest.approx(33.3, abs=0.1)


@needs_neo4j
def test_critical_path(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1", timeout=10),
        Task(id="b", dag_id="d1", timeout=20, depends_on=["a"]),
        Task(id="c", dag_id="d1", timeout=5, depends_on=["a"]),
    ])
    cp = graph.critical_path("d1")
    assert cp == ["a", "b"]  # 10+20=30 > 10+5=15


@needs_neo4j
def test_export_import(graph, prefix):
    dag = DAG(id="d1", name="Export Test")
    graph.create_dag(dag)
    graph.create_tasks([
        Task(id="a", dag_id="d1", name="Task A"),
        Task(id="b", dag_id="d1", name="Task B", depends_on=["a"]),
    ])
    exported = graph.export_dag("d1")
    assert exported["dag"]["name"] == "Export Test"
    assert len(exported["tasks"]) == 2

    # Import into a fresh graph with different prefix
    from graph import TaskGraph
    prefix2 = f"reimport_{uuid.uuid4().hex[:8]}_"
    g2 = TaskGraph("bolt://localhost:7687", "neo4j", "password", prefix=prefix2)
    try:
        g2.import_dag(exported)
        fetched = g2.get_dag("d1")
        assert fetched.name == "Export Test"
        tasks = g2.get_tasks_by_dag("d1")
        assert len(tasks) == 2
    finally:
        g2.delete_all()
        g2.close()


@needs_neo4j
def test_delete_task(graph):
    dag = DAG(id="d1")
    graph.create_dag(dag)
    graph.create_task(Task(id="a", dag_id="d1"))
    graph.delete_task("a")
    assert graph.get_task("a") is None


# ── Template tests ────────────────────────────────────────────────────────────

def test_ci_pipeline_template():
    from templates import ci_pipeline
    dag, tasks = ci_pipeline()
    assert dag.id == "ci-pipeline"
    assert len(tasks) == 5
    deploy = next(t for t in tasks if t.id == "deploy")
    assert "docker-build" in deploy.depends_on


def test_device_provisioning_template():
    from templates import device_provisioning
    dag, tasks = device_provisioning(device_ids=["esp32-01", "esp32-02"])
    assert dag.fail_fast is False
    # 1 discover + 3 per device (auth, provision, verify) * 2
    assert len(tasks) == 7


def test_inference_pipeline_template():
    from templates import inference_pipeline
    dag, tasks = inference_pipeline()
    coral = next(t for t in tasks if t.id == "inference-coral")
    assert coral.resource_requirements == {"tpu": 1}
    aggregate = next(t for t in tasks if t.id == "aggregate")
    assert "inference-coral" in aggregate.depends_on
    assert "inference-jetson" in aggregate.depends_on


def test_worktree_template():
    from templates import worktree_test_runner
    dag, tasks = worktree_test_runner()
    agg = next(t for t in tasks if t.id == "aggregate-results")
    assert len(agg.depends_on) == 3  # one per worktree


# ── GH Actions bridge (no Neo4j needed for template-based test) ───────────────

@needs_neo4j
def test_gh_actions_generation(graph):
    from templates import ci_pipeline
    from gh_actions import dag_to_workflow
    dag, tasks = ci_pipeline()
    graph.create_dag(dag)
    graph.create_tasks(tasks)
    yaml_str = dag_to_workflow(graph, "ci-pipeline")
    assert "name: CI Pipeline" in yaml_str
    assert "needs:" in yaml_str
    assert "actions/checkout@v4" in yaml_str
