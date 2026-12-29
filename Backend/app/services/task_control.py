"""In-flight task execution controller for Pause, Resume, Stop, and Dynamic Modification."""

import asyncio
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ActiveTaskHandle:
    """Runtime control state for a single running LangGraph task."""

    task_id: int
    user_id: int
    pause_event: asyncio.Event = field(default_factory=asyncio.Event)
    stopped: bool = False
    pending_modifications: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        # Set means running (not paused)
        self.pause_event.set()


class ActiveTaskController:
    """Tracks active tasks so users can pause, stop, or modify them mid-run."""

    def __init__(self) -> None:
        self._tasks: Dict[int, ActiveTaskHandle] = {}

    def register(self, task_id: int, user_id: int) -> ActiveTaskHandle:
        """Register a newly started task."""
        handle = ActiveTaskHandle(task_id=task_id, user_id=user_id)
        self._tasks[task_id] = handle
        return handle

    def unregister(self, task_id: int) -> None:
        """Remove task handle once pipeline finishes."""
        handle = self._tasks.pop(task_id, None)
        if handle:
            handle.pause_event.set()

    def get(self, task_id: int) -> Optional[ActiveTaskHandle]:
        """Return active handle for task_id if running."""
        return self._tasks.get(task_id)

    def pause(self, task_id: int, user_id: int) -> bool:
        """Pause an active task owned by user_id."""
        handle = self._tasks.get(task_id)
        if not handle or handle.user_id != user_id:
            return False
        handle.pause_event.clear()
        return True

    def resume(self, task_id: int, user_id: int) -> bool:
        """Resume a paused task owned by user_id."""
        handle = self._tasks.get(task_id)
        if not handle or handle.user_id != user_id:
            return False
        handle.pause_event.set()
        return True

    def stop(self, task_id: int, user_id: int) -> bool:
        """Request immediate stop for an active task."""
        handle = self._tasks.get(task_id)
        if not handle or handle.user_id != user_id:
            return False
        handle.stopped = True
        handle.pause_event.set()
        return True

    def queue_modification(self, task_id: int, user_id: int, instruction: str) -> bool:
        """Queue a mid-task instruction update without restarting the task."""
        handle = self._tasks.get(task_id)
        if not handle or handle.user_id != user_id:
            return False
        cleaned = instruction.strip()
        if not cleaned:
            return False
        handle.pending_modifications.append(cleaned)
        # Ensure paused task wakes up to process the modification if needed
        handle.pause_event.set()
        return True

    async def wait_if_paused(self, task_id: int) -> None:
        """Block cleanly while the task is paused."""
        handle = self._tasks.get(task_id)
        if handle:
            await handle.pause_event.wait()

    def is_stopped(self, task_id: int) -> bool:
        """Return True if the user stopped this task."""
        handle = self._tasks.get(task_id)
        return bool(handle and handle.stopped)

    def pop_modification(self, task_id: int) -> Optional[str]:
        """Pop all queued mid-task instructions combined, or None."""
        handle = self._tasks.get(task_id)
        if not handle or not handle.pending_modifications:
            return None
        combined = "; ".join(handle.pending_modifications)
        handle.pending_modifications.clear()
        return combined


active_task_controller = ActiveTaskController()
