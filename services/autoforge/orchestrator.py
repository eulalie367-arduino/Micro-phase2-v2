"""
AutoForge Orchestrator — coordinates feature execution via NATS + Neo4j.

Subjects used:
  autoforge.work.queue  — publishes WorkItem (workers consume)
  autoforge.results     — subscribes to WorkResult (workers publish)
  autoforge.progress    — publishes ProgressStats every 10 s
  autoforge.logs        — subscribes (log aggregation, optional)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Set

import nats
from nats.aio.client import Client as NATSClient

from .graph import FeatureGraph
from .models import FeatureStatus, ProgressStats, WorkItem, WorkResult

logger = logging.getLogger(__name__)

# How often (seconds) to scan for newly-ready features
POLL_INTERVAL = 5
# How often (seconds) to broadcast progress stats
PROGRESS_INTERVAL = 10
# Seconds before an in_progress feature is considered stale and reset
STALE_TIMEOUT = 300


class AutoForgeOrchestrator:
    def __init__(
        self,
        nats_url: str,
        neo4j_uri: str,
        neo4j_user: str,
        neo4j_password: str,
    ):
        self.nats_url = nats_url
        self.neo4j_uri = neo4j_uri
        self.neo4j_user = neo4j_user
        self.neo4j_password = neo4j_password

        self._nc: NATSClient | None = None
        self._graph: FeatureGraph | None = None

        # Track which feature IDs are currently published (in_progress)
        # so we don't double-publish
        self._in_flight: Set[str] = set()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        logger.info("Connecting to NATS at %s", self.nats_url)
        self._nc = await nats.connect(self.nats_url)
        logger.info("Connecting to Neo4j at %s", self.neo4j_uri)
        self._graph = FeatureGraph(
            self.neo4j_uri, self.neo4j_user, self.neo4j_password
        )

    async def close(self) -> None:
        if self._nc:
            await self._nc.close()
        if self._graph:
            self._graph.close()

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    async def run(self) -> None:
        await self.connect()

        # Subscribe to results coming back from workers
        await self._nc.subscribe("autoforge.results", cb=self._handle_result)
        logger.info("Subscribed to autoforge.results")

        # Launch background tasks
        poll_task = asyncio.create_task(self._poll_loop())
        progress_task = asyncio.create_task(self._progress_loop())
        stale_task = asyncio.create_task(self._stale_reaper_loop())

        try:
            await asyncio.gather(poll_task, progress_task, stale_task)
        except asyncio.CancelledError:
            pass
        finally:
            await self.close()

    # ------------------------------------------------------------------
    # Polling loop — publishes newly-ready features
    # ------------------------------------------------------------------

    async def _poll_loop(self) -> None:
        while True:
            try:
                await self._publish_ready_features()
            except Exception:
                logger.exception("Error in poll loop")
            await asyncio.sleep(POLL_INTERVAL)

    async def _publish_ready_features(self) -> None:
        ready = self._graph.get_ready_features()
        published = 0
        for feature in ready:
            if feature.id in self._in_flight:
                # Already dispatched; skip (idempotency)
                continue

            # Mark as in_progress in the graph
            self._graph.mark_status(feature.id, FeatureStatus.in_progress.value)
            self._in_flight.add(feature.id)

            work_item = WorkItem(
                feature_id=feature.id,
                feature_name=feature.name,
                category=feature.category,
                steps=feature.steps,
                context=(
                    f"Category: {feature.category}\n"
                    f"Priority: {feature.priority}"
                ),
            )
            await self._nc.publish(
                "autoforge.work.queue", work_item.to_nats_payload()
            )
            published += 1
            logger.info(
                "Published feature %s (%s) to work queue", feature.id, feature.name
            )

        if published:
            logger.info("Published %d ready features this cycle", published)

    # ------------------------------------------------------------------
    # Result handler
    # ------------------------------------------------------------------

    async def _handle_result(self, msg) -> None:
        try:
            result = WorkResult.from_nats_payload(msg.data)
        except Exception:
            logger.exception("Failed to parse WorkResult")
            return

        logger.info(
            "Result received for %s: %s", result.feature_id, result.status
        )
        self._in_flight.discard(result.feature_id)

        # Update the specific feature status
        self._graph.mark_status(
            result.feature_id, result.status.value, result.notes
        )

        # If it failed, propagate 'skipped' to all dependents using the engine
        if result.status == FeatureStatus.failing:
            from .engine import TaskGraphEngine
            all_features = self._graph.get_all_features()
            engine = TaskGraphEngine(all_features)
            changed_ids = engine.update_task_status(
                result.feature_id, result.status, result.notes
            )
            # engine.update_task_status returns the failed ID plus all skipped IDs
            for skipped_id in changed_ids:
                if skipped_id == result.feature_id:
                    continue
                feat = engine.features[skipped_id]
                logger.warning("Propagating failure: Skipping %s", skipped_id)
                self._graph.mark_status(
                    skipped_id, feat.status.value, feat.notes
                )

        # Immediately check for features that are now unblocked
        await self._publish_ready_features()

    # ------------------------------------------------------------------
    # Progress broadcast
    # ------------------------------------------------------------------

    async def _progress_loop(self) -> None:
        while True:
            try:
                stats = self._graph.get_stats()
                await self._nc.publish(
                    "autoforge.progress", stats.to_nats_payload()
                )
                logger.debug("Progress: %s", stats.model_dump())
            except Exception:
                logger.exception("Error broadcasting progress")
            await asyncio.sleep(PROGRESS_INTERVAL)

    # ------------------------------------------------------------------
    # Stale in_progress feature reaper
    # ------------------------------------------------------------------

    async def _stale_reaper_loop(self) -> None:
        """
        Periodically reset features stuck in in_progress back to pending
        so a new worker can pick them up. This handles worker crashes.
        """
        while True:
            await asyncio.sleep(STALE_TIMEOUT)
            try:
                all_features = self._graph.get_all_features()
                for f in all_features:
                    if f.status == FeatureStatus.in_progress and f.id not in self._in_flight:
                        logger.warning(
                            "Feature %s appears stale — resetting to pending", f.id
                        )
                        self._graph.mark_status(
                            f.id, FeatureStatus.pending.value,
                            "Reset by orchestrator (stale)"
                        )
            except Exception:
                logger.exception("Error in stale reaper")


# ------------------------------------------------------------------
# Entry point when run directly
# ------------------------------------------------------------------

async def _main() -> None:
    logging.basicConfig(level=logging.INFO)
    orch = AutoForgeOrchestrator(
        nats_url=os.getenv("NATS_URL", "nats://localhost:4222"),
        neo4j_uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        neo4j_user=os.getenv("NEO4J_USER", "neo4j"),
        neo4j_password=os.getenv("NEO4J_PASSWORD", "password"),
    )
    await orch.run()


if __name__ == "__main__":
    asyncio.run(_main())
