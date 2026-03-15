"""
AutoForge Worker — picks up WorkItems from NATS and calls Claude to implement them.

Subjects:
  Subscribes to : autoforge.work.queue
  Publishes to  : autoforge.results
  Publishes to  : autoforge.logs
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from typing import Optional

import anthropic
import nats
from nats.aio.client import Client as NATSClient

from .models import CodeChange, FeatureStatus, WorkItem, WorkResult

logger = logging.getLogger(__name__)

CLAUDE_MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """\
You are AutoForge, an autonomous coding agent. You will be given a software \
feature to implement described by its name, category, and verification steps.

Your task:
1. Read the feature verification steps carefully.
2. Implement the minimal code needed to satisfy those steps.
3. Return a structured JSON response (and ONLY valid JSON) in this exact schema:

{
  "status": "passing" | "failing",
  "notes": "<brief explanation of what you did or why it fails>",
  "code_changes": [
    {"file": "<relative path>", "content": "<full file content>"},
    ...
  ]
}

Rules:
- "status" must be "passing" if you believe your implementation satisfies all \
steps, otherwise "failing".
- "notes" should be concise (1-3 sentences).
- "code_changes" lists every file you create or modify. Each entry must include \
the complete file content (not a diff).
- Do NOT include markdown fences or any text outside the JSON object.
"""


class AutoForgeWorker:
    def __init__(
        self,
        nats_url: str,
        claude_api_key: str,
        worker_id: Optional[str] = None,
    ):
        self.nats_url = nats_url
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self._claude = anthropic.Anthropic(api_key=claude_api_key)
        self._nc: NATSClient | None = None
        self._active = True

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        logger.info("[%s] Connecting to NATS at %s", self.worker_id, self.nats_url)
        self._nc = await nats.connect(self.nats_url)

    async def close(self) -> None:
        self._active = False
        if self._nc:
            await self._nc.close()

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    async def run(self) -> None:
        await self.connect()
        logger.info("[%s] Subscribing to autoforge.work.queue", self.worker_id)

        sub = await self._nc.subscribe(
            "autoforge.work.queue", cb=self._handle_work_item
        )
        logger.info("[%s] Ready — waiting for work items", self.worker_id)

        try:
            while self._active:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await sub.unsubscribe()
            await self.close()

    # ------------------------------------------------------------------
    # Work item handler
    # ------------------------------------------------------------------

    async def _handle_work_item(self, msg) -> None:
        try:
            work_item = WorkItem.from_nats_payload(msg.data)
        except Exception:
            logger.exception("[%s] Failed to parse WorkItem", self.worker_id)
            return

        logger.info(
            "[%s] Picked up feature %s (%s)",
            self.worker_id, work_item.feature_id, work_item.feature_name
        )
        await self._publish_log(
            work_item.feature_id,
            f"Starting implementation of '{work_item.feature_name}'"
        )

        result = await self._implement_feature(work_item)

        await self._nc.publish("autoforge.results", result.to_nats_payload())
        logger.info(
            "[%s] Reported %s for feature %s",
            self.worker_id, result.status, work_item.feature_id
        )

    # ------------------------------------------------------------------
    # Claude integration
    # ------------------------------------------------------------------

    async def _implement_feature(self, work_item: WorkItem) -> WorkResult:
        user_message = self._build_user_message(work_item)

        try:
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self._claude.messages.create(
                    model=CLAUDE_MODEL,
                    max_tokens=4096,
                    system=SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": user_message}],
                ),
            )
            raw = response.content[0].text.strip()
        except Exception as exc:
            logger.exception(
                "[%s] Claude API call failed for %s",
                self.worker_id, work_item.feature_id
            )
            return WorkResult(
                feature_id=work_item.feature_id,
                status=FeatureStatus.failing,
                notes=f"Claude API error: {exc}",
            )

        return self._parse_claude_response(work_item.feature_id, raw)

    @staticmethod
    def _build_user_message(work_item: WorkItem) -> str:
        steps_text = "\n".join(
            f"  {i + 1}. {step}" for i, step in enumerate(work_item.steps)
        )
        return (
            f"Feature: {work_item.feature_name}\n"
            f"Category: {work_item.category}\n"
            f"Context: {work_item.context}\n\n"
            f"Verification Steps:\n{steps_text}\n\n"
            "Please implement this feature and return the JSON response."
        )

    @staticmethod
    def _parse_claude_response(feature_id: str, raw: str) -> WorkResult:
        # Strip accidental markdown fences
        if raw.startswith("```"):
            lines = raw.splitlines()
            raw = "\n".join(
                line for line in lines
                if not line.strip().startswith("```")
            )

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("Could not parse Claude JSON: %s … %s", raw[:200], exc)
            return WorkResult(
                feature_id=feature_id,
                status=FeatureStatus.failing,
                notes=f"Failed to parse response JSON: {exc}",
            )

        status_str = data.get("status", "failing")
        try:
            status = FeatureStatus(status_str)
        except ValueError:
            status = FeatureStatus.failing

        code_changes = [
            CodeChange(file=cc["file"], content=cc["content"])
            for cc in data.get("code_changes", [])
            if "file" in cc and "content" in cc
        ]

        return WorkResult(
            feature_id=feature_id,
            status=status,
            notes=data.get("notes", ""),
            code_changes=code_changes,
        )

    # ------------------------------------------------------------------
    # Log helper
    # ------------------------------------------------------------------

    async def _publish_log(self, feature_id: str, message: str) -> None:
        payload = json.dumps(
            {"worker_id": self.worker_id, "feature_id": feature_id, "message": message}
        ).encode()
        try:
            await self._nc.publish("autoforge.logs", payload)
        except Exception:
            pass  # Logging failures are non-fatal


# ------------------------------------------------------------------
# Entry point when run directly
# ------------------------------------------------------------------

async def _main() -> None:
    logging.basicConfig(level=logging.INFO)
    worker = AutoForgeWorker(
        nats_url=os.getenv("NATS_URL", "nats://localhost:4222"),
        claude_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(_main())
