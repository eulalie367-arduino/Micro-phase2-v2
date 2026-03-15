"""
Neo4j-backed DAG storage for the Task Graph Engine.
Handles task CRUD, dependency management, cycle detection, topological sort,
ready-task resolution, and graph serialization.
"""

from __future__ import annotations

import json
from collections import deque
from datetime import datetime
from typing import Any

from neo4j import GraphDatabase

from models import DAG, DAGProgress, DAGStatus, Task, TaskStatus


class TaskGraph:
    def __init__(self, uri: str, user: str, password: str, prefix: str = ""):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self._prefix = prefix  # for test isolation
        self._ensure_constraints()

    def _ensure_constraints(self):
        with self.driver.session() as s:
            s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (t:TaskNode) REQUIRE t.id IS UNIQUE")
            s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (d:DAGNode) REQUIRE d.id IS UNIQUE")

    def close(self):
        self.driver.close()

    def _t(self, task_id: str) -> str:
        return f"{self._prefix}{task_id}" if self._prefix else task_id

    def _d(self, dag_id: str) -> str:
        return f"{self._prefix}{dag_id}" if self._prefix else dag_id

    # ── DAG CRUD ──────────────────────────────────────────────────────────

    def create_dag(self, dag: DAG) -> DAG:
        with self.driver.session() as s:
            s.execute_write(self._upsert_dag, self._d(dag.id), dag)
        return dag

    @staticmethod
    def _upsert_dag(tx, dag_id: str, dag: DAG):
        created = dag.created_at.isoformat() if dag.created_at else datetime.utcnow().isoformat()
        status = dag.status if isinstance(dag.status, str) else dag.status.value
        tx.run("""
            MERGE (d:DAGNode {id: $id})
            SET d.name = $name, d.status = $status,
                d.created_at = $created_at,
                d.max_concurrency = $max_concurrency,
                d.fail_fast = $fail_fast
        """, id=dag_id, name=dag.name, status=status,
            created_at=created,
            max_concurrency=dag.max_concurrency,
            fail_fast=dag.fail_fast)

    def get_dag(self, dag_id: str) -> DAG | None:
        with self.driver.session() as s:
            r = s.run("MATCH (d:DAGNode {id: $id}) RETURN d", id=self._d(dag_id)).single()
        if not r:
            return None
        n = r["d"]
        return DAG(
            id=dag_id, name=n.get("name", ""), status=DAGStatus(n["status"]),
            max_concurrency=n.get("max_concurrency", 0),
            fail_fast=n.get("fail_fast", True),
        )

    def update_dag_status(self, dag_id: str, status: DAGStatus, **kwargs):
        sets = ["d.status = $status"]
        params: dict[str, Any] = {"id": self._d(dag_id), "status": status if isinstance(status, str) else status.value}
        for k, v in kwargs.items():
            sets.append(f"d.{k} = ${k}")
            params[k] = v.isoformat() if isinstance(v, datetime) else v
        with self.driver.session() as s:
            s.run(f"MATCH (d:DAGNode {{id: $id}}) SET {', '.join(sets)}", **params)

    # ── Task CRUD ─────────────────────────────────────────────────────────

    def create_task(self, task: Task) -> Task:
        with self.driver.session() as s:
            s.execute_write(self._upsert_task, self._t(task.id), self._d(task.dag_id), task)
            for dep_id in task.depends_on:
                s.execute_write(self._add_dep, self._t(task.id), self._t(dep_id))
        return task

    def create_tasks(self, tasks: list[Task]):
        with self.driver.session() as s:
            for task in tasks:
                s.execute_write(self._upsert_task, self._t(task.id), self._d(task.dag_id), task)
            for task in tasks:
                for dep_id in task.depends_on:
                    s.execute_write(self._add_dep, self._t(task.id), self._t(dep_id))

    @staticmethod
    def _upsert_task(tx, task_id: str, dag_id: str, task: Task):
        status = task.status if isinstance(task.status, str) else task.status.value
        tx.run("""
            MERGE (t:TaskNode {id: $id})
            SET t.dag_id = $dag_id, t.name = $name, t.status = $status,
                t.priority = $priority, t.timeout = $timeout,
                t.retry_count = $retry_count, t.max_retries = $max_retries,
                t.resource_requirements = $resources, t.metadata = $metadata,
                t.context = $context
        """, id=task_id, dag_id=dag_id, name=task.name, status=status,
            priority=task.priority, timeout=task.timeout,
            retry_count=task.retry_count, max_retries=task.max_retries,
            resources=json.dumps(task.resource_requirements),
            metadata=json.dumps(task.metadata),
            context=json.dumps(task.context))

    @staticmethod
    def _add_dep(tx, task_id: str, dep_id: str):
        tx.run("""
            MATCH (t:TaskNode {id: $task_id}), (d:TaskNode {id: $dep_id})
            MERGE (t)-[:DEPENDS_ON]->(d)
        """, task_id=task_id, dep_id=dep_id)

    def get_task(self, task_id: str) -> Task | None:
        with self.driver.session() as s:
            r = s.run("""
                MATCH (t:TaskNode {id: $id})
                OPTIONAL MATCH (t)-[:DEPENDS_ON]->(dep)
                RETURN t, collect(dep.id) AS deps
            """, id=self._t(task_id)).single()
        if not r:
            return None
        deps = [d[len(self._prefix):] if self._prefix and d.startswith(self._prefix) else d for d in r["deps"]]
        return self._node_to_task(r["t"], deps, task_id)

    def get_tasks_by_dag(self, dag_id: str) -> list[Task]:
        with self.driver.session() as s:
            records = s.run("""
                MATCH (t:TaskNode {dag_id: $dag_id})
                OPTIONAL MATCH (t)-[:DEPENDS_ON]->(dep)
                RETURN t, collect(dep.id) AS deps
                ORDER BY t.priority ASC
            """, dag_id=self._d(dag_id)).data()
        tasks = []
        for r in records:
            raw_id = r["t"]["id"]
            stripped = raw_id[len(self._prefix):] if self._prefix and raw_id.startswith(self._prefix) else raw_id
            deps = [d[len(self._prefix):] if self._prefix and d.startswith(self._prefix) else d for d in r["deps"]]
            tasks.append(self._node_to_task(r["t"], deps, stripped))
        return tasks

    def _node_to_task(self, node, deps: list[str], original_id: str) -> Task:
        return Task(
            id=original_id,
            dag_id=node.get("dag_id", "")[len(self._prefix):] if self._prefix else node.get("dag_id", ""),
            name=node.get("name", ""),
            status=TaskStatus(node["status"]),
            priority=node.get("priority", 10),
            timeout=node.get("timeout", 300),
            retry_count=node.get("retry_count", 0),
            max_retries=node.get("max_retries", 0),
            resource_requirements=json.loads(node.get("resource_requirements", "{}")),
            metadata=json.loads(node.get("metadata", "{}")),
            depends_on=deps,
            error=node.get("error"),
            context=json.loads(node.get("context", "{}")),
        )

    def update_task_status(self, task_id: str, status: TaskStatus, **kwargs):
        sets = ["t.status = $status"]
        params: dict[str, Any] = {"id": self._t(task_id), "status": status if isinstance(status, str) else status.value}
        for k, v in kwargs.items():
            sets.append(f"t.{k} = ${k}")
            if isinstance(v, datetime):
                params[k] = v.isoformat()
            elif isinstance(v, dict):
                params[k] = json.dumps(v)
            else:
                params[k] = v
        with self.driver.session() as s:
            s.run(f"MATCH (t:TaskNode {{id: $id}}) SET {', '.join(sets)}", **params)

    def delete_task(self, task_id: str):
        with self.driver.session() as s:
            s.run("MATCH (t:TaskNode {id: $id}) DETACH DELETE t", id=self._t(task_id))

    # ── Dependency and DAG validation ─────────────────────────────────────

    def has_cycle(self, dag_id: str) -> bool:
        tasks = self.get_tasks_by_dag(dag_id)
        adj: dict[str, list[str]] = {t.id: t.depends_on for t in tasks}
        visited: set[str] = set()
        path: set[str] = set()

        def dfs(node: str) -> bool:
            if node in path:
                return True
            if node in visited:
                return False
            visited.add(node)
            path.add(node)
            for dep in adj.get(node, []):
                if dfs(dep):
                    return True
            path.discard(node)
            return False

        return any(dfs(t.id) for t in tasks if t.id not in visited)

    def validate_dag(self, dag_id: str, declared_tasks: list[Task] | None = None) -> list[str]:
        errors = []
        tasks = self.get_tasks_by_dag(dag_id)
        task_ids = {t.id for t in tasks}
        # Check declared deps that may not have been stored (MERGE skips missing)
        check_tasks = declared_tasks if declared_tasks else tasks
        check_ids = {t.id for t in check_tasks}
        for t in check_tasks:
            for dep in t.depends_on:
                if dep not in check_ids:
                    errors.append(f"Task {t.id} depends on non-existent task {dep}")
        if self.has_cycle(dag_id):
            errors.append("DAG contains a cycle")
        return errors

    # ── Topological sort ──────────────────────────────────────────────────

    def topological_sort(self, dag_id: str) -> list[str]:
        tasks = self.get_tasks_by_dag(dag_id)
        in_degree: dict[str, int] = {t.id: 0 for t in tasks}
        adj: dict[str, list[str]] = {t.id: [] for t in tasks}
        for t in tasks:
            for dep in t.depends_on:
                if dep in adj:
                    adj[dep].append(t.id)
                    in_degree[t.id] += 1

        queue = deque(tid for tid, deg in in_degree.items() if deg == 0)
        result: list[str] = []
        while queue:
            node = queue.popleft()
            result.append(node)
            for child in adj[node]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    queue.append(child)
        return result

    # ── Ready task resolution ─────────────────────────────────────────────

    def get_ready_tasks(self, dag_id: str) -> list[Task]:
        with self.driver.session() as s:
            records = s.run("""
                MATCH (t:TaskNode {dag_id: $dag_id, status: 'pending'})
                WHERE NOT EXISTS {
                    MATCH (t)-[:DEPENDS_ON]->(dep)
                    WHERE dep.status <> 'completed'
                }
                OPTIONAL MATCH (t)-[:DEPENDS_ON]->(dep2)
                RETURN t, collect(dep2.id) AS deps
                ORDER BY t.priority ASC
            """, dag_id=self._d(dag_id)).data()
        tasks = []
        for r in records:
            raw_id = r["t"]["id"]
            stripped = raw_id[len(self._prefix):] if self._prefix and raw_id.startswith(self._prefix) else raw_id
            deps = [d[len(self._prefix):] if self._prefix and d.startswith(self._prefix) else d for d in r["deps"]]
            tasks.append(self._node_to_task(r["t"], deps, stripped))
        return tasks

    # ── Critical path ─────────────────────────────────────────────────────

    def critical_path(self, dag_id: str) -> list[str]:
        tasks = self.get_tasks_by_dag(dag_id)
        task_map = {t.id: t for t in tasks}
        memo: dict[str, tuple[float, list[str]]] = {}

        def longest(tid: str) -> tuple[float, list[str]]:
            if tid in memo:
                return memo[tid]
            t = task_map[tid]
            children = [c for c in tasks if tid in c.depends_on]
            if not children:
                result = (float(t.timeout), [tid])
            else:
                best_len, best_path = 0.0, []
                for c in children:
                    cl, cp = longest(c.id)
                    if cl > best_len:
                        best_len, best_path = cl, cp
                result = (float(t.timeout) + best_len, [tid] + best_path)
            memo[tid] = result
            return result

        roots = [t.id for t in tasks if not t.depends_on]
        if not roots:
            return []
        best_len, best_path = 0.0, []
        for r in roots:
            rl, rp = longest(r)
            if rl > best_len:
                best_len, best_path = rl, rp
        return best_path

    # ── Cancellation propagation ──────────────────────────────────────────

    def cancel_downstream(self, task_id: str):
        tasks = self.get_tasks_by_dag(
            self.get_task(task_id).dag_id if self.get_task(task_id) else ""
        )
        adj: dict[str, list[str]] = {t.id: [] for t in tasks}
        for t in tasks:
            for dep in t.depends_on:
                if dep in adj:
                    adj[dep].append(t.id)

        queue = deque(adj.get(task_id, []))
        cancelled = set()
        while queue:
            cid = queue.popleft()
            if cid not in cancelled:
                cancelled.add(cid)
                self.update_task_status(cid, TaskStatus.CANCELLED)
                queue.extend(adj.get(cid, []))
        return cancelled

    # ── Progress ──────────────────────────────────────────────────────────

    def get_progress(self, dag_id: str) -> DAGProgress:
        tasks = self.get_tasks_by_dag(dag_id)
        counts: dict[str, int] = {}
        for t in tasks:
            sv = t.status if isinstance(t.status, str) else t.status.value
            counts[sv] = counts.get(sv, 0) + 1
        total = len(tasks)
        done = counts.get("completed", 0)
        return DAGProgress(
            dag_id=dag_id, total=total,
            pending=counts.get("pending", 0), queued=counts.get("queued", 0),
            running=counts.get("running", 0), completed=done,
            failed=counts.get("failed", 0), timed_out=counts.get("timed_out", 0),
            cancelled=counts.get("cancelled", 0), skipped=counts.get("skipped", 0),
            percent_complete=round(done / total * 100, 1) if total else 0.0,
        )

    # ── Serialization ────────────────────────────────────────────────────

    def export_dag(self, dag_id: str) -> dict:
        dag = self.get_dag(dag_id)
        tasks = self.get_tasks_by_dag(dag_id)
        return {
            "dag": dag.dict() if dag else {},
            "tasks": [t.dict() for t in tasks],
        }

    def import_dag(self, data: dict):
        dag_data = data.get("dag", {})
        if dag_data:
            dag = DAG.parse_obj(dag_data)
            self.create_dag(dag)
        for t_data in data.get("tasks", []):
            task = Task.parse_obj(t_data)
            self.create_task(task)

    # ── Cleanup ───────────────────────────────────────────────────────────

    def delete_dag(self, dag_id: str):
        with self.driver.session() as s:
            s.run("MATCH (t:TaskNode {dag_id: $dag_id}) DETACH DELETE t", dag_id=self._d(dag_id))
            s.run("MATCH (d:DAGNode {id: $dag_id}) DELETE d", dag_id=self._d(dag_id))

    def delete_all(self):
        with self.driver.session() as s:
            if self._prefix:
                s.run("MATCH (t:TaskNode) WHERE t.id STARTS WITH $p DETACH DELETE t", p=self._prefix)
                s.run("MATCH (d:DAGNode) WHERE d.id STARTS WITH $p DELETE d", p=self._prefix)
            else:
                s.run("MATCH (t:TaskNode) DETACH DELETE t")
                s.run("MATCH (d:DAGNode) DELETE d")
