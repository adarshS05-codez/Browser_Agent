"""Task orchestration service: persists tasks and runs LangGraph asynchronously."""

import asyncio
from typing import List

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.graph import agent_graph
from app.core.websocket_manager import ws_manager
from app.database.database import get_session_factory
from app.models.task_model import Task
from app.schemas.task_schema import TaskCreateRequest, TaskResponse
from app.utils.logger import get_logger

logger = get_logger(__name__)


class TaskService:
    """Coordinates task creation, background LangGraph execution, and history."""

    async def create_and_start_task(
        self,
        db: AsyncSession,
        user_id: int,
        payload: TaskCreateRequest,
    ) -> TaskResponse:
        """Create a task row in PostgreSQL and schedule LangGraph execution."""
        task = Task(
            user_id=user_id,
            command_text=payload.command_text.strip(),
            input_mode=payload.input_mode,
            status="queued",
        )
        db.add(task)
        await db.flush()
        await db.refresh(task)
        await db.commit()

        logger.info(
            "Created task_id=%s for user_id=%s mode=%s target_tab_id=%s",
            task.id,
            user_id,
            task.input_mode,
            payload.target_tab_id,
        )

        # Run the LangGraph pipeline in the background so the HTTP POST returns immediately
        asyncio.create_task(
            self._run_task_pipeline(
                task_id=task.id,
                user_id=user_id,
                command_text=task.command_text,
                target_tab_id=payload.target_tab_id,
            )
        )
        return TaskResponse.model_validate(task)

    async def list_user_tasks(self, db: AsyncSession, user_id: int) -> List[TaskResponse]:
        """Return recent tasks for the authenticated user, newest first."""
        result = await db.execute(
            select(Task)
            .where(Task.user_id == user_id)
            .order_by(desc(Task.created_at))
            .limit(50)
        )
        tasks = result.scalars().all()
        return [TaskResponse.model_validate(t) for t in tasks]

    async def get_task(self, db: AsyncSession, user_id: int, task_id: int) -> TaskResponse:
        """Return a single task owned by the user."""
        result = await db.execute(
            select(Task).where(Task.id == task_id, Task.user_id == user_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found.",
            )
        return TaskResponse.model_validate(task)

    async def _run_task_pipeline(
        self,
        task_id: int,
        user_id: int,
        command_text: str,
        target_tab_id: int | None,
    ) -> None:
        """Execute LangGraph workflow and persist results back to Neon PostgreSQL."""
        session_factory = get_session_factory()
        try:
            final_state = await agent_graph.ainvoke(
                {
                    "user_id": user_id,
                    "task_id": task_id,
                    "command_text": command_text,
                    "target_tab_id": target_tab_id,
                }
            )
            status_val = final_state.get("status", "completed")
            final_response = final_state.get("final_response", "Task completed.")
            plan_steps = final_state.get("plan_steps", [])
            action_logs = final_state.get("action_logs", [])
            error_message = final_response if status_val == "failed" else None
        except Exception as exc:
            logger.exception("Task pipeline failed for task_id=%s", task_id)
            status_val = "failed"
            final_response = f"Sorry, something went wrong: {exc}"
            plan_steps = []
            action_logs = []
            error_message = str(exc)

        async with session_factory() as session:
            result = await session.execute(select(Task).where(Task.id == task_id))
            task = result.scalar_one_or_none()
            if task:
                task.status = status_val
                task.plan_steps = plan_steps
                task.action_logs = action_logs
                task.final_response = final_response
                task.error_message = error_message
                await session.commit()

        await ws_manager.send_to_ui(
            user_id,
            {
                "type": "task_completed",
                "task_id": task_id,
                "status": status_val,
                "final_response": final_response,
                "plan_steps": plan_steps,
                "action_logs": action_logs,
            },
        )


task_service = TaskService()
