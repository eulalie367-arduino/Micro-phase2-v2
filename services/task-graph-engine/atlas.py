"""
ATLAS integration — connects the task graph engine to autoforge
and the ATLAS multi-AI orchestration system.

Provides:
  - Autoforge → DAG bridge (run autoforge features as a task graph)
  - ATLAS agent DAG templates (researcher, architect, engineer, reviewer, publisher)
  - Worktree CI DAG that tests all branches via the task graph engine
  - Self-improvement loop DAG (Phase 4 of ATLAS roadmap)
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from models import DAG, Task, TaskStatus


# ── Autoforge → Task Graph bridge ────────────────────────────────────────────

def autoforge_to_dag(features_db: str = ".autoforge/features.db",
                      dag_id: str = "autoforge-features") -> tuple[DAG, list[Task]]:
    """
    Read autoforge features.db (SQLite) and convert the feature dependency
    graph into a Task Graph Engine DAG.
    """
    import sqlite3
    conn = sqlite3.connect(features_db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT id, name, category, status, priority, depends_on_indices, steps
        FROM features ORDER BY priority ASC
    """).fetchall()
    conn.close()

    dag = DAG(id=dag_id, name="AutoForge Feature Pipeline", fail_fast=False)
    tasks = []

    for row in rows:
        deps = []
        if row["depends_on_indices"]:
            dep_indices = json.loads(row["depends_on_indices"])
            deps = [f"af-{idx}" for idx in dep_indices]

        status_map = {
            "pending": TaskStatus.PENDING,
            "in_progress": TaskStatus.RUNNING,
            "passing": TaskStatus.COMPLETED,
            "failing": TaskStatus.FAILED,
            "skipped": TaskStatus.SKIPPED,
        }
        af_status = row["status"] or "pending"
        task_status = status_map.get(af_status, TaskStatus.PENDING)

        tasks.append(Task(
            id=f"af-{row['id']}",
            dag_id=dag_id,
            name=row["name"],
            status=task_status,
            priority=row["priority"] or 10,
            depends_on=deps,
            timeout=600,
            max_retries=1,
            metadata={
                "category": row["category"],
                "steps": row["steps"],
                "autoforge_id": row["id"],
            },
        ))

    return dag, tasks


# ── ATLAS agent pipeline DAG ─────────────────────────────────────────────────

def atlas_agent_pipeline(dag_id: str = "atlas-pipeline",
                          goal: str = "implement feature") -> tuple[DAG, list[Task]]:
    """
    ATLAS Phase 2 agent pipeline:
      Goal → Planner(Claude) → Researcher(Gemini) → Architect(Claude)
           → Engineer(ChatGPT) → Tester(ChatGPT) → Publisher(gh CLI)
    """
    dag = DAG(id=dag_id, name=f"ATLAS: {goal}", fail_fast=True)
    tasks = [
        Task(id="plan", dag_id=dag_id, name="Planner",
             priority=0, timeout=120,
             metadata={"model": "claude", "role": "planner", "goal": goal}),
        Task(id="research", dag_id=dag_id, name="Researcher",
             priority=1, timeout=300,
             depends_on=["plan"],
             metadata={"model": "gemini", "role": "researcher"}),
        Task(id="architect", dag_id=dag_id, name="Architect",
             priority=2, timeout=180,
             depends_on=["research"],
             metadata={"model": "claude", "role": "architect"}),
        Task(id="engineer", dag_id=dag_id, name="Engineer",
             priority=3, timeout=600,
             depends_on=["architect"],
             metadata={"model": "chatgpt", "role": "engineer"}),
        Task(id="test", dag_id=dag_id, name="Tester",
             priority=4, timeout=300,
             depends_on=["engineer"],
             metadata={"model": "chatgpt", "role": "tester"}),
        Task(id="review", dag_id=dag_id, name="Reviewer",
             priority=5, timeout=120,
             depends_on=["test"],
             metadata={"model": "claude", "role": "reviewer"}),
        Task(id="publish", dag_id=dag_id, name="Publisher",
             priority=6, timeout=120,
             depends_on=["review"],
             metadata={"tool": "gh", "role": "publisher"}),
    ]
    return dag, tasks


# ── Worktree CI DAG ──────────────────────────────────────────────────────────

def worktree_ci_dag(dag_id: str = "worktree-ci") -> tuple[DAG, list[Task]]:
    """
    Discover all git worktrees and create a parallel test DAG:
      lint → [test-worktree-1, test-worktree-2, ...] → aggregate → report
    """
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True, text=True, cwd="/mnt/c/Users/patrick/Documents/Micro"
    )

    worktrees = []
    current_wt: Dict[str, str] = {}
    for line in result.stdout.strip().split("\n"):
        if line.startswith("worktree "):
            if current_wt:
                worktrees.append(current_wt)
            current_wt = {"path": line.split(" ", 1)[1]}
        elif line.startswith("branch "):
            current_wt["branch"] = line.split("/")[-1]
        elif line == "":
            if current_wt:
                worktrees.append(current_wt)
            current_wt = {}
    if current_wt:
        worktrees.append(current_wt)

    dag = DAG(id=dag_id, name="Worktree CI", fail_fast=False)
    tasks = [
        Task(id="lint", dag_id=dag_id, name="Lint All",
             priority=0, timeout=120,
             metadata={"command": "python3 -m flake8 services/ tests/ --max-line-length=120 --count"}),
    ]

    test_ids = []
    for wt in worktrees:
        branch = wt.get("branch", "unknown")
        tid = f"test-{branch}"
        test_ids.append(tid)
        tasks.append(Task(
            id=tid, dag_id=dag_id, name=f"Test {branch}",
            priority=1, timeout=120,
            depends_on=["lint"],
            metadata={
                "worktree_path": wt["path"],
                "branch": branch,
                "command": f"cd {wt['path']} && python3 -m pytest tests/ --ignore=tests/benchmark -v --tb=short",
            },
        ))

    tasks.append(Task(
        id="aggregate", dag_id=dag_id, name="Aggregate Results",
        priority=2, timeout=30,
        depends_on=test_ids,
    ))

    tasks.append(Task(
        id="gh-actions-sync", dag_id=dag_id, name="Sync GH Actions Workflow",
        priority=3, timeout=60,
        depends_on=["aggregate"],
        metadata={"action": "generate_workflow_from_dag"},
    ))

    return dag, tasks


# ── Self-improvement DAG (ATLAS Phase 4) ──────────────────────────────────────

def self_improvement_dag(dag_id: str = "self-improve") -> tuple[DAG, list[Task]]:
    """
    ATLAS Phase 4: Meta-agent analyzes system, proposes improvements,
    implements them, tests, and creates PR.
    """
    dag = DAG(id=dag_id, name="Self-Improvement Cycle", fail_fast=True)
    tasks = [
        Task(id="analyze-logs", dag_id=dag_id, name="Analyze Execution Logs",
             priority=0, timeout=120,
             metadata={"model": "claude", "action": "analyze_logs"}),
        Task(id="identify-bottlenecks", dag_id=dag_id, name="Identify Bottlenecks",
             priority=1, timeout=120,
             depends_on=["analyze-logs"],
             metadata={"model": "claude", "action": "identify_bottlenecks"}),
        Task(id="propose-improvements", dag_id=dag_id, name="Propose Improvements",
             priority=2, timeout=180,
             depends_on=["identify-bottlenecks"],
             metadata={"model": "claude", "action": "propose_improvements"}),
        Task(id="implement", dag_id=dag_id, name="Generate Code",
             priority=3, timeout=600,
             depends_on=["propose-improvements"],
             metadata={"model": "claude-sonnet-4-6", "action": "implement"}),
        Task(id="test-changes", dag_id=dag_id, name="Test Changes",
             priority=4, timeout=300,
             depends_on=["implement"],
             metadata={"command": "python3 -m pytest tests/ --ignore=tests/benchmark -v"}),
        Task(id="create-pr", dag_id=dag_id, name="Create PR",
             priority=5, timeout=120,
             depends_on=["test-changes"],
             metadata={"tool": "gh", "action": "create_pr"}),
    ]
    return dag, tasks


# ── Registry ──────────────────────────────────────────────────────────────────

ATLAS_TEMPLATES = {
    "autoforge": autoforge_to_dag,
    "atlas-pipeline": atlas_agent_pipeline,
    "worktree-ci": worktree_ci_dag,
    "self-improve": self_improvement_dag,
}
