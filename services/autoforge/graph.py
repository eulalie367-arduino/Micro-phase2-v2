"""
Neo4j interface for AutoForge-v2.

Feature nodes coexist with the hardware topology nodes (SBC, Hardware, ESP32)
already managed by system-graph/graph_mapper.py. We use the :Feature label
exclusively so there is no collision.

Schema:
  (:Feature {id, name, category, steps, status, priority, notes})
  (:Feature)-[:DEPENDS_ON]->(:Feature)
"""
from __future__ import annotations

import json
import logging
from typing import List, Optional

from neo4j import GraphDatabase, Driver

from .models import Feature, FeatureStatus, ProgressStats

logger = logging.getLogger(__name__)


class FeatureGraph:
    def __init__(self, uri: str, user: str, password: str):
        self.driver: Driver = GraphDatabase.driver(uri, auth=(user, password))
        self._ensure_constraints()

    # ------------------------------------------------------------------
    # Schema / setup
    # ------------------------------------------------------------------

    def _ensure_constraints(self) -> None:
        with self.driver.session() as session:
            # Unique constraint on Feature.id
            session.run(
                "CREATE CONSTRAINT feature_id_unique IF NOT EXISTS "
                "FOR (f:Feature) REQUIRE f.id IS UNIQUE"
            )

    def close(self) -> None:
        self.driver.close()

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def create_features(self, features: List[Feature]) -> None:
        """Create Feature nodes and DEPENDS_ON edges in a single transaction."""
        with self.driver.session() as session:
            session.execute_write(self._write_features, features)

    @staticmethod
    def _write_features(tx, features: List[Feature]) -> None:
        # Upsert nodes first
        for f in features:
            tx.run(
                """
                MERGE (feat:Feature {id: $id})
                SET feat.name      = $name,
                    feat.category  = $category,
                    feat.steps     = $steps,
                    feat.status    = $status,
                    feat.priority  = $priority,
                    feat.notes     = $notes
                """,
                id=f.id,
                name=f.name,
                category=f.category,
                steps=json.dumps(f.steps),
                status=f.status.value,
                priority=f.priority,
                notes=f.notes,
            )

        # Create DEPENDS_ON edges
        for f in features:
            for dep_id in f.depends_on:
                tx.run(
                    """
                    MATCH (child:Feature {id: $child_id})
                    MATCH (parent:Feature {id: $parent_id})
                    MERGE (child)-[:DEPENDS_ON]->(parent)
                    """,
                    child_id=f.id,
                    parent_id=dep_id,
                )

    def mark_status(
        self, feature_id: str, status: str, notes: str = ""
    ) -> None:
        with self.driver.session() as session:
            session.execute_write(
                self._update_status, feature_id, status, notes
            )

    @staticmethod
    def _update_status(tx, feature_id: str, status: str, notes: str) -> None:
        tx.run(
            """
            MATCH (f:Feature {id: $id})
            SET f.status = $status, f.notes = $notes
            """,
            id=feature_id,
            status=status,
            notes=notes,
        )

    def delete_all_features(self) -> None:
        """Remove all Feature nodes and their relationships. Use with care."""
        with self.driver.session() as session:
            session.run("MATCH (f:Feature) DETACH DELETE f")

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def get_ready_features(self) -> List[Feature]:
        """
        Return features that are 'pending' AND whose every dependency
        (if any) has status 'passing'.

        A feature with no dependencies is immediately ready when pending.
        """
        with self.driver.session() as session:
            result = session.run(
                """
                MATCH (f:Feature {status: 'pending'})
                WHERE NOT EXISTS {
                    MATCH (f)-[:DEPENDS_ON]->(dep:Feature)
                    WHERE dep.status <> 'passing'
                }
                RETURN f
                ORDER BY f.priority DESC, f.name ASC
                """
            )
            return [self._record_to_feature(r["f"]) for r in result]

    def get_all_features(self) -> List[Feature]:
        with self.driver.session() as session:
            result = session.run(
                """
                MATCH (f:Feature)
                OPTIONAL MATCH (f)-[:DEPENDS_ON]->(dep:Feature)
                RETURN f, collect(dep.id) AS deps
                ORDER BY f.priority DESC, f.name ASC
                """
            )
            features = []
            for record in result:
                f = self._record_to_feature(record["f"])
                f.depends_on = record["deps"]
                features.append(f)
            return features

    def get_feature(self, feature_id: str) -> Optional[Feature]:
        with self.driver.session() as session:
            result = session.run(
                "MATCH (f:Feature {id: $id}) RETURN f LIMIT 1",
                id=feature_id,
            )
            record = result.single()
            if record is None:
                return None
            return self._record_to_feature(record["f"])

    def get_stats(self) -> ProgressStats:
        with self.driver.session() as session:
            result = session.run(
                """
                MATCH (f:Feature)
                RETURN f.status AS status, count(*) AS cnt
                """
            )
            counts = {row["status"]: row["cnt"] for row in result}

        stats = ProgressStats(
            pending=counts.get("pending", 0),
            in_progress=counts.get("in_progress", 0),
            passing=counts.get("passing", 0),
            failing=counts.get("failing", 0),
            skipped=counts.get("skipped", 0),
        )
        stats.total = sum(
            [stats.pending, stats.in_progress, stats.passing,
             stats.failing, stats.skipped]
        )
        return stats

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _record_to_feature(node) -> Feature:
        raw_steps = node.get("steps", "[]")
        try:
            steps = json.loads(raw_steps) if isinstance(raw_steps, str) else raw_steps
        except (json.JSONDecodeError, TypeError):
            steps = []

        return Feature(
            id=node["id"],
            name=node.get("name", ""),
            category=node.get("category", "general"),
            steps=steps,
            depends_on=[],          # not materialised in the node itself
            status=FeatureStatus(node.get("status", "pending")),
            priority=node.get("priority", 0),
            notes=node.get("notes", "") or "",
        )
