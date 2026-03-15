"""
Task Graph Execution Engine — dispatches tasks via NATS, tracks progress,
handles retries, timeouts, and cancellation propagation.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime

import nats

from graph import TaskGraph
from models import (
    DAG, DAGProgress, DAGStatus, Task, TaskResult, TaskStatus, WorkItem,
)

log = logging.getLogger("task-graph-engine")


class TaskGraphEngine:
    def __init__(self, graph: TaskGraph, nats_url: str = "nats://localhost:4222",
                 poll_interval: float = 2.0, progress_interval: float = 5.0):
        self.graph = graph
        self.nats_url = nats_url
        self.poll_interval = poll_interval
        self.progress_interval = progress_interval
        self._nc = None
        self._in_flight: set[str] = set()
        self._task_dispatched_at: dict[str, float] = {}
        self._running = False

    async def connect(self):
        self._nc = await nats.connect(self.nats_url)
        await self._nc.subscribe("task.results", cb=self._on_result)
        log.info("connected to NATS at %s", self.nats_url)

    async def close(self):
        if self._nc:
            await self._nc.drain()
        self._running = False

    # ── Execute a DAG ─────────────────────────────────────────────────────

    async def execute_dag(self, dag_id: str):
        dag = self.graph.get_dag(dag_id)
        if not dag:
            raise ValueError(f"DAG {dag_id} not found")

        errors = self.graph.validate_dag(dag_id)
        if errors:
            raise ValueError(f"DAG validation failed: {errors}")

        self.graph.update_dag_status(dag_id, DAGStatus.RUNNING, started_at=datetime.utcnow())
        self._running = True
        log.info("executing DAG %s", dag_id)

        progress_task = asyncio.create_task(self._progress_loop(dag_id))
        dispatch_task = asyncio.create_task(self._dispatch_loop(dag_id))
        timeout_task = asyncio.create_task(self._timeout_loop(dag_id))

        try:
            while self._running:
                progress = self.graph.get_progress(dag_id)
                terminal = progress.completed + progress.failed + progress.timed_out + progress.cancelled + progress.skipped
                if terminal >= progress.total:
                    break
                await asyncio.sleep(self.poll_interval)
        finally:
            self._running = False
            for t in (progress_task, dispatch_task, timeout_task):
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass

        # Final status
        progress = self.graph.get_progress(dag_id)
        if progress.failed or progress.timed_out:
            final_status = DAGStatus.FAILED
        elif progress.cancelled:
            final_status = DAGStatus.CANCELLED
        else:
            final_status = DAGStatus.COMPLETED

        self.graph.update_dag_status(dag_id, final_status, completed_at=datetime.utcnow())
        log.info("DAG %s finished: %s (%d/%d completed)", dag_id, final_status.value,
                 progress.completed, progress.total)
        return progress

    # ── Dispatch loop ─────────────────────────────────────────────────────

    async def _dispatch_loop(self, dag_id: str):
        dag = self.graph.get_dag(dag_id)
        while self._running:
            ready = self.graph.get_ready_tasks(dag_id)
            for task in ready:
                if task.id in self._in_flight:
                    continue
                if dag and dag.max_concurrency > 0 and len(self._in_flight) >= dag.max_concurrency:
                    break
                await self._dispatch_task(task)
            await asyncio.sleep(self.poll_interval)

    async def _dispatch_task(self, task: Task):
        self.graph.update_task_status(task.id, TaskStatus.RUNNING, start_time=datetime.utcnow())
        self._in_flight.add(task.id)
        self._task_dispatched_at[task.id] = time.monotonic()

        work_item = WorkItem(
            task_id=task.id, dag_id=task.dag_id,
            name=task.name, metadata=task.metadata, context=task.context,
        )
        await self._nc.publish("task.execute", work_item.to_nats_payload())
        log.info("dispatched task %s", task.id)

    # ── Result handler ────────────────────────────────────────────────────

    async def _on_result(self, msg):
        try:
            result = TaskResult.from_nats_payload(msg.data)
        except Exception as e:
            log.error("bad result payload: %s", e)
            return

        task = self.graph.get_task(result.task_id)
        if not task:
            return

        self._in_flight.discard(result.task_id)
        self._task_dispatched_at.pop(result.task_id, None)

        if result.status == TaskStatus.FAILED and task.retry_count < task.max_retries:
            self.graph.update_task_status(
                result.task_id, TaskStatus.PENDING,
                retry_count=task.retry_count + 1,
                error=result.error,
            )
            log.info("retrying task %s (%d/%d)", result.task_id, task.retry_count + 1, task.max_retries)
            return

        update_kwargs: dict = {
            "end_time": datetime.utcnow(),
            "error": result.error,
        }
        if result.context_updates:
            merged = {**task.context, **result.context_updates}
            update_kwargs["context"] = merged

        self.graph.update_task_status(result.task_id, result.status, **update_kwargs)
        log.info("task %s → %s", result.task_id, result.status.value)

        # Fail-fast cancellation
        dag = self.graph.get_dag(task.dag_id)
        if result.status in (TaskStatus.FAILED, TaskStatus.TIMED_OUT) and dag and dag.fail_fast:
            cancelled = self.graph.cancel_downstream(result.task_id)
            if cancelled:
                log.info("cancelled %d downstream tasks from %s", len(cancelled), result.task_id)

    # ── Timeout loop ──────────────────────────────────────────────────────

    async def _timeout_loop(self, dag_id: str):
        while self._running:
            now = time.monotonic()
            tasks = self.graph.get_tasks_by_dag(dag_id)
            for t in tasks:
                if t.status == TaskStatus.RUNNING and t.id in self._task_dispatched_at:
                    elapsed = now - self._task_dispatched_at[t.id]
                    if elapsed > t.timeout:
                        self.graph.update_task_status(t.id, TaskStatus.TIMED_OUT,
                                                      end_time=datetime.utcnow(),
                                                      error=f"timed out after {t.timeout}s")
                        self._in_flight.discard(t.id)
                        self._task_dispatched_at.pop(t.id, None)
                        log.warning("task %s timed out after %ds", t.id, t.timeout)
            await asyncio.sleep(self.poll_interval)

    # ── Progress loop ─────────────────────────────────────────────────────

    async def _progress_loop(self, dag_id: str):
        while self._running:
            progress = self.graph.get_progress(dag_id)
            cp = self.graph.critical_path(dag_id)
            if cp:
                tasks = self.graph.get_tasks_by_dag(dag_id)
                task_map = {t.id: t for t in tasks}
                remaining = sum(task_map[tid].timeout for tid in cp
                               if tid in task_map and task_map[tid].status == TaskStatus.PENDING)
                progress.critical_path_estimate = remaining
            await self._nc.publish("task.progress", progress.to_nats_payload())
            await asyncio.sleep(self.progress_interval)
