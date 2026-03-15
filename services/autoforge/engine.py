"""
Task Graph Engine — in-memory DAG logic for AutoForge-v2.

Handles cycle detection, state propagation, and task readiness logic
independent of the persistence layer (Neo4j).
"""
from __future__ import annotations

import logging
from collections import defaultdict, deque
from typing import Dict, List, Set, Optional

from .models import Feature, FeatureStatus

logger = logging.getLogger(__name__)


class TaskGraphEngine:
    def __init__(self, features: List[Feature]):
        self.features: Dict[str, Feature] = {f.id: f for f in features}
        # Adjacency list: task_id -> list of dependent task_ids (children)
        self.dependents: Dict[str, List[str]] = defaultdict(list)
        # Inverse adjacency: task_id -> list of dependency task_ids (parents)
        self.dependencies: Dict[str, List[str]] = defaultdict(list)

        for f in features:
            for dep_id in f.depends_on:
                self.dependents[dep_id].append(f.id)
                self.dependencies[f.id].append(dep_id)

    def validate(self) -> None:
        """
        Check for cycles and missing dependencies.
        Raises ValueError if any issues are found.
        """
        # 1. Check for missing dependencies
        for fid, deps in self.dependencies.items():
            for dep_id in deps:
                if dep_id not in self.features:
                    raise ValueError(f"Feature '{fid}' depends on missing feature '{dep_id}'")

        # 2. Cycle detection (using DFS)
        visited = set()
        path = set()

        def has_cycle(fid: str) -> bool:
            visited.add(fid)
            path.add(fid)
            for neighbor in self.dependents[fid]:
                if neighbor not in visited:
                    if has_cycle(neighbor):
                        return True
                elif neighbor in path:
                    return True
            path.remove(fid)
            return False

        for fid in self.features:
            if fid not in visited:
                if has_cycle(fid):
                    raise ValueError(f"Cycle detected in task graph involving '{fid}'")

        logger.info("Task graph validated successfully (no cycles, no missing deps)")

    def get_ready_tasks(self) -> List[Feature]:
        """
        Return features that are 'pending' and have all dependencies 'passing'.
        """
        ready = []
        for fid, feature in self.features.items():
            if feature.status != FeatureStatus.pending:
                continue

            deps = self.dependencies[fid]
            if not deps:
                ready.append(feature)
                continue

            all_passed = True
            for dep_id in deps:
                dep_feat = self.features.get(dep_id)
                if not dep_feat or dep_feat.status != FeatureStatus.passing:
                    all_passed = False
                    break

            if all_passed:
                ready.append(feature)

        # Sort by priority (descending)
        ready.sort(key=lambda x: x.priority, reverse=True)
        return ready

    def update_task_status(self, task_id: str, status: FeatureStatus, notes: str = "") -> List[str]:
        """
        Update a task's status and handle downstream propagation.
        If a task fails, all its dependents are marked as 'skipped'.

        Returns a list of task IDs whose status was changed as a result.
        """
        if task_id not in self.features:
            return []

        feature = self.features[task_id]
        feature.status = status
        feature.notes = notes
        changed = [task_id]

        if status == FeatureStatus.failing:
            # Propagate 'skipped' status to all downstream dependents
            queue = deque(self.dependents[task_id])
            while queue:
                curr_id = queue.popleft()
                curr_feat = self.features[curr_id]
                if curr_feat.status != FeatureStatus.skipped:
                    curr_feat.status = FeatureStatus.skipped
                    curr_feat.notes = f"Skipped because dependency '{task_id}' failed."
                    changed.append(curr_id)
                    # Add its children to queue to propagate further
                    queue.extend(self.dependents[curr_id])

        return changed

    def get_mermaid_graph(self) -> str:
        """
        Generate a Mermaid diagram string for the current graph state.
        """
        lines = ["graph TD"]
        # Define styles for statuses
        lines.append("  classDef pending fill:#f9f,stroke:#333,stroke-width:2px")
        lines.append("  classDef in_progress fill:#00f,color:#fff,stroke:#333,stroke-width:2px")
        lines.append("  classDef passing fill:#0f0,stroke:#333,stroke-width:2px")
        lines.append("  classDef failing fill:#f00,color:#fff,stroke:#333,stroke-width:2px")
        lines.append("  classDef skipped fill:#ccc,stroke:#333,stroke-width:1px")

        for fid, feature in self.features.items():
            status_val = feature.status.value
            # Use name if available, otherwise id
            display_name = feature.name.replace('"', "'")
            lines.append(f'  {fid}["{display_name}"]::: {status_val}')

        for fid, children in self.dependents.items():
            for child_id in children:
                lines.append(f"  {fid} --> {child_id}")

        return "\n".join(lines)

    def get_stats(self) -> Dict[str, int]:
        """Return counts of tasks in each status."""
        stats = defaultdict(int)
        for f in self.features.values():
            stats[f.status.value] += 1
        stats["total"] = len(self.features)
        return dict(stats)
