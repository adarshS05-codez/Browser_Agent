"""Manages human-in-the-loop approval gates for sensitive browser actions."""

import asyncio
import uuid
from typing import Any, Dict, Optional

from app.core.websocket_manager import ws_manager
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ApprovalManager:
    """Suspends execution on sensitive steps until the user approves or rejects."""

    def __init__(self) -> None:
        self._pending: Dict[str, asyncio.Future] = {}
        self._task_index: Dict[int, set[str]] = {}

    async def request_approval(
        self,
        user_id: int,
        task_id: int,
        step: Dict[str, Any],
        timeout: float = 120.0,
    ) -> Dict[str, Any]:
        """Notify the frontend UI and wait for the user's approval decision."""
        approval_id = str(uuid.uuid4())
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._pending[approval_id] = future
        self._task_index.setdefault(task_id, set()).add(approval_id)

        await ws_manager.send_to_ui(
            user_id,
            {
                "type": "approval_required",
                "task_id": task_id,
                "approval_id": approval_id,
                "step": step,
                "message": step.get(
                    "description", "This action requires your confirmation."
                ),
            },
        )
        logger.info(
            "Waiting for user approval_id=%s on task_id=%s", approval_id, task_id
        )

        try:
            decision = await asyncio.wait_for(future, timeout=timeout)
            return decision
        except asyncio.TimeoutError:
            return {
                "approved": False,
                "note": "Approval request timed out.",
            }
        finally:
            self._pending.pop(approval_id, None)
            ids = self._task_index.get(task_id)
            if ids:
                ids.discard(approval_id)
                if not ids:
                    self._task_index.pop(task_id, None)

    def resolve_approval(
        self, approval_id: str, approved: bool, note: Optional[str] = None
    ) -> bool:
        """Resolve a pending approval future from the REST API."""
        future = self._pending.get(approval_id)
        if future and not future.done():
            future.set_result({"approved": approved, "note": note})
            return True
        return False

    def cancel_for_task(self, task_id: int, note: str = "Task stopped by user.") -> int:
        """Cancel any pending approval prompts belonging to task_id."""
        approval_ids = list(self._task_index.get(task_id, set()))
        cancelled = 0
        for approval_id in approval_ids:
            if self.resolve_approval(approval_id, approved=False, note=note):
                cancelled += 1
        return cancelled


approval_manager = ApprovalManager()
