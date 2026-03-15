"""
Tests for ATLAS integration — agent pipeline DAGs, worktree CI, self-improvement.
"""

import json
import os
import sys
import uuid

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parents[1] / "services" / "task-graph-engine"))

from models import DAG, Task, TaskStatus


# ── Neo4j check ───────────────────────────────────────────────────────────────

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


# ── ATLAS pipeline template ──────────────────────────────────────────────────

def test_atlas_pipeline_has_all_agents():
    from atlas import atlas_agent_pipeline
    dag, tasks = atlas_agent_pipeline(goal="build dashboard")
    assert dag.name == "ATLAS: build dashboard"
    assert len(tasks) == 7
    roles = [t.metadata["role"] if "role" in t.metadata else t.metadata.get("tool") for t in tasks]
    assert roles == ["planner", "researcher", "architect", "engineer", "tester", "reviewer", "publisher"]


def test_atlas_pipeline_dependency_chain():
    from atlas import atlas_agent_pipeline
    _, tasks = atlas_agent_pipeline()
    task_map = {t.id: t for t in tasks}
    assert task_map["research"].depends_on == ["plan"]
    assert task_map["architect"].depends_on == ["research"]
    assert task_map["engineer"].depends_on == ["architect"]
    assert task_map["publish"].depends_on == ["review"]


def test_atlas_pipeline_model_assignments():
    from atlas import atlas_agent_pipeline
    _, tasks = atlas_agent_pipeline()
    task_map = {t.id: t for t in tasks}
    assert task_map["plan"].metadata["model"] == "claude"
    assert task_map["research"].metadata["model"] == "gemini"
    assert task_map["engineer"].metadata["model"] == "chatgpt"


# ── Worktree CI ───────────────────────────────────────────────────────────────

def test_worktree_ci_discovers_worktrees():
    from atlas import worktree_ci_dag
    dag, tasks = worktree_ci_dag()
    assert dag.id == "worktree-ci"
    # Should have lint + N test tasks + aggregate + gh-actions-sync
    assert len(tasks) >= 4  # at least lint + 1 worktree + aggregate + sync
    lint = next(t for t in tasks if t.id == "lint")
    assert lint.depends_on == []
    agg = next(t for t in tasks if t.id == "aggregate")
    assert len(agg.depends_on) >= 1  # at least one test task


def test_worktree_ci_test_tasks_depend_on_lint():
    from atlas import worktree_ci_dag
    _, tasks = worktree_ci_dag()
    test_tasks = [t for t in tasks if t.id.startswith("test-")]
    for t in test_tasks:
        assert "lint" in t.depends_on


def test_worktree_ci_gh_sync_depends_on_aggregate():
    from atlas import worktree_ci_dag
    _, tasks = worktree_ci_dag()
    sync = next(t for t in tasks if t.id == "gh-actions-sync")
    assert "aggregate" in sync.depends_on


# ── Self-improvement DAG ─────────────────────────────────────────────────────

def test_self_improvement_has_full_loop():
    from atlas import self_improvement_dag
    dag, tasks = self_improvement_dag()
    assert dag.fail_fast is True
    assert len(tasks) == 6
    ids = [t.id for t in tasks]
    assert ids == ["analyze-logs", "identify-bottlenecks", "propose-improvements",
                   "implement", "test-changes", "create-pr"]


def test_self_improvement_linear_chain():
    from atlas import self_improvement_dag
    _, tasks = self_improvement_dag()
    for i in range(1, len(tasks)):
        assert tasks[i].depends_on == [tasks[i - 1].id]


# ── Neo4j integration ────────────────────────────────────────────────────────

@needs_neo4j
def test_atlas_pipeline_seed_and_query(graph):
    from atlas import atlas_agent_pipeline
    dag, tasks = atlas_agent_pipeline(goal="test seeding")
    graph.create_dag(dag)
    graph.create_tasks(tasks)

    ready = graph.get_ready_tasks(dag.id)
    assert len(ready) == 1
    assert ready[0].id == "plan"

    # Complete planner → research becomes ready
    graph.update_task_status("plan", TaskStatus.COMPLETED)
    ready2 = graph.get_ready_tasks(dag.id)
    assert any(t.id == "research" for t in ready2)


@needs_neo4j
def test_worktree_ci_seed_and_progress(graph):
    from atlas import worktree_ci_dag
    dag, tasks = worktree_ci_dag()
    graph.create_dag(dag)
    graph.create_tasks(tasks)

    progress = graph.get_progress(dag.id)
    assert progress.total == len(tasks)
    assert progress.pending == len(tasks)
    assert progress.percent_complete == 0.0


@needs_neo4j
def test_atlas_critical_path(graph):
    from atlas import atlas_agent_pipeline
    dag, tasks = atlas_agent_pipeline()
    graph.create_dag(dag)
    graph.create_tasks(tasks)

    cp = graph.critical_path(dag.id)
    # Should be the full linear chain
    assert cp[0] == "plan"
    assert cp[-1] == "publish"
    assert len(cp) == 7


# ── Template registry ────────────────────────────────────────────────────────

def test_atlas_templates_registered():
    from atlas import ATLAS_TEMPLATES
    assert "autoforge" in ATLAS_TEMPLATES
    assert "atlas-pipeline" in ATLAS_TEMPLATES
    assert "worktree-ci" in ATLAS_TEMPLATES
    assert "self-improve" in ATLAS_TEMPLATES
