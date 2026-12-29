"""Task orchestration service: persists tasks and runs LangGraph asynchronously."""

import asyncio
from pathlib import Path
from typing import List

from fastapi import HTTPException, status
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from sqlalchemy import delete, desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.graph import agent_graph
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.database.database import get_session_factory
from app.executor.approval_manager import approval_manager
from app.models.task_model import Task
from app.schemas.task_schema import QuickAskResponse, TaskCreateRequest, TaskResponse
from app.services.export_service import resolve_generated_file
from app.services.task_control import active_task_controller
from app.utils.logger import get_logger

logger = get_logger(__name__)


MAX_TASK_HISTORY = 15
ACTIVE_DB_STATUSES = ("queued", "planning", "executing", "retrying", "paused")


class TaskService:
    """Coordinates task creation, background LangGraph execution, and history."""

    async def cleanup_stale_tasks(self) -> int:
        """Mark any leftover active DB tasks as aborted on backend startup."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(
                update(Task)
                .where(Task.status.in_(ACTIVE_DB_STATUSES))
                .values(
                    status="aborted",
                    error_message="Task interrupted when backend restarted.",
                    final_response="Task interrupted when backend restarted.",
                )
            )
            await session.commit()
            return result.rowcount or 0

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

        # Keep only the latest 15 tasks per user in PostgreSQL
        stale_ids_result = await db.execute(
            select(Task.id)
            .where(Task.user_id == user_id)
            .order_by(desc(Task.created_at), desc(Task.id))
            .offset(MAX_TASK_HISTORY)
        )
        stale_ids = [row[0] for row in stale_ids_result.all()]
        if stale_ids:
            await db.execute(delete(Task).where(Task.id.in_(stale_ids)))

        await db.commit()

        logger.info(
            "Created task_id=%s for user_id=%s mode=%s target_tab_id=%s",
            task.id,
            user_id,
            task.input_mode,
            payload.target_tab_id,
        )

        # Broadcast immediately so any open workspace/sidepanel syncs the new task
        await ws_manager.send_to_ui(
            user_id,
            {
                "type": "task_status",
                "task_id": task.id,
                "status": "queued",
                "command_text": task.command_text,
                "created_at": task.created_at.isoformat() if task.created_at else None,
            },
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
            .order_by(desc(Task.created_at), desc(Task.id))
            .limit(MAX_TASK_HISTORY)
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

    async def quick_ask(self, query: str) -> QuickAskResponse:
        """Answer quick info/suggestion questions without blocking active browser tasks."""
        settings = get_settings()
        if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GROQ_API_KEY is not configured.",
            )

        llm = ChatGroq(
            api_key=settings.GROQ_API_KEY,
            model=settings.GROQ_MODEL,
            temperature=0.3,
        )
        prompt = (
            "You are Pisuke, a flexible AI Browser Assistant. "
            "Answer the user's question concisely in 1-3 clear sentences (matching English/Hinglish tone) "
            "and suggest 2 smart, specific, actionable next steps relevant to their query.\n"
            'Return ONLY valid JSON: {"answer": "...", "suggestions": [{"category": "NEXT STEP", "title": "...", "subtitle": "...", "command": "..."}]}'
        )
        try:
            resp = await llm.ainvoke(
                [SystemMessage(content=prompt), HumanMessage(content=query.strip())]
            )
            import json
            import re

            raw = str(resp.content).strip()
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            parsed = json.loads(match.group(0) if match else raw)
            raw_sug = parsed.get("suggestions", [])
            clean_sug = []
            for item in raw_sug[:3]:
                if isinstance(item, dict) and item.get("title"):
                    clean_sug.append(
                        {
                            "category": str(item.get("category") or "NEXT STEP").upper(),
                            "title": str(item["title"]),
                            "subtitle": str(item.get("subtitle") or ""),
                            "command": str(item.get("command") or item["title"]),
                        }
                    )
                elif isinstance(item, str):
                    clean_sug.append(
                        {
                            "category": "NEXT STEP",
                            "title": item,
                            "subtitle": "",
                            "command": item,
                        }
                    )
            return QuickAskResponse(
                answer=str(parsed.get("answer") or raw).strip(),
                suggestions=clean_sug,
            )
        except Exception:
            return QuickAskResponse(
                answer="I couldn't parse a structured answer right now. Try asking in a simpler phrase.",
                suggestions=[],
            )

    async def _set_task_status_in_db(
        self,
        db: AsyncSession,
        user_id: int,
        task_id: int,
        new_status: str,
        final_response: str | None = None,
    ) -> Task | None:
        """Update an owned task row status in PostgreSQL immediately."""
        result = await db.execute(
            select(Task).where(Task.id == task_id, Task.user_id == user_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            return None
        task.status = new_status
        if final_response is not None:
            task.final_response = final_response
        await db.commit()
        await db.refresh(task)
        return task

    async def pause_task(self, db: AsyncSession, user_id: int, task_id: int) -> dict:
        """Pause an active running task (or clear stale non-running DB task)."""
        if not active_task_controller.pause(task_id, user_id):
            stale = await self._set_task_status_in_db(
                db, user_id, task_id, "aborted", "Previous task session ended."
            )
            if stale:
                await ws_manager.send_to_ui(
                    user_id,
                    {
                        "type": "task_completed",
                        "task_id": task_id,
                        "status": "aborted",
                        "final_response": "Previous task session ended.",
                    },
                )
            raise HTTPException(status_code=404, detail="No active running task to pause.")

        await self._set_task_status_in_db(db, user_id, task_id, "paused")
        await ws_manager.send_to_ui(
            user_id, {"type": "task_status", "task_id": task_id, "status": "paused"}
        )
        return {"ok": True, "task_id": task_id, "status": "paused"}

    async def resume_task(self, db: AsyncSession, user_id: int, task_id: int) -> dict:
        """Resume a paused task."""
        if not active_task_controller.resume(task_id, user_id):
            stale = await self._set_task_status_in_db(
                db, user_id, task_id, "aborted", "Previous task session ended."
            )
            if stale:
                await ws_manager.send_to_ui(
                    user_id,
                    {
                        "type": "task_completed",
                        "task_id": task_id,
                        "status": "aborted",
                        "final_response": "Previous task session ended.",
                    },
                )
            raise HTTPException(status_code=404, detail="No paused task to resume.")

        await self._set_task_status_in_db(db, user_id, task_id, "executing")
        await ws_manager.send_to_ui(
            user_id, {"type": "task_status", "task_id": task_id, "status": "executing"}
        )
        return {"ok": True, "task_id": task_id, "status": "executing"}

    async def stop_task(self, db: AsyncSession, user_id: int, task_id: int) -> dict:
        """Stop a live task or clean up an orphaned DB-active task cleanly."""
        was_live = active_task_controller.stop(task_id, user_id)
        approval_manager.cancel_for_task(task_id, note="Task stopped by user.")

        task = await self._set_task_status_in_db(
            db, user_id, task_id, "aborted", "Task stopped."
        )
        if not was_live and not task:
            raise HTTPException(status_code=404, detail="Task not found.")

        await ws_manager.send_to_ui(
            user_id,
            {
                "type": "task_completed",
                "task_id": task_id,
                "status": "aborted",
                "final_response": "Task stopped.",
            },
        )
        return {"ok": True, "task_id": task_id, "status": "aborted"}

    async def modify_task(self, user_id: int, task_id: int, instruction: str) -> dict:
        """Queue a live mid-task modification without restarting."""
        if not active_task_controller.queue_modification(task_id, user_id, instruction):
            raise HTTPException(status_code=404, detail="Task is not currently active.")
        await ws_manager.send_to_ui(
            user_id,
            {"type": "task_modifying", "task_id": task_id, "instruction": instruction},
        )
        return {"ok": True, "task_id": task_id, "queued": True}

    def get_downloadable_file(self, user_id: int, filename: str) -> Path:
        """Verify file ownership and return the resolved path for download."""
        if not filename.startswith(f"u{user_id}_"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this generated file.",
            )
        try:
            return resolve_generated_file(filename)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    async def _run_task_pipeline(
        self,
        task_id: int,
        user_id: int,
        command_text: str,
        target_tab_id: int | None,
    ) -> None:
        """Execute LangGraph workflow and persist results back to Neon PostgreSQL."""
        session_factory = get_session_factory()
        active_task_controller.register(task_id=task_id, user_id=user_id)
        collected_count = 0
        try:
            final_state = await agent_graph.ainvoke(
                {
                    "user_id": user_id,
                    "task_id": task_id,
                    "command_text": command_text,
                    "target_tab_id": target_tab_id,
                },
                config={"recursion_limit": 90},
            )
            status_val = final_state.get("status", "completed")
            mode_val = final_state.get("mode", "automation")
            final_response = final_state.get("final_response", "Task completed.")
            plan_steps = final_state.get("plan_steps", [])
            action_logs = final_state.get("action_logs", [])
            generated_file = final_state.get("generated_file")
            suggestions = final_state.get("suggestions", [])
            collected_count = len(final_state.get("collected_data") or [])
            if active_task_controller.is_stopped(task_id):
                status_val = "aborted"
                final_response = "Task stopped."
            error_message = final_response if status_val == "failed" else None
            # Keep raw exception text out of user-facing fields; keep it in server logs only
            if status_val == "failed" and final_response:
                lower_msg = final_response.lower()
                if any(
                    tok in lower_msg
                    for tok in ("traceback", "jsondecodeerror", "expecting ','", "line ", "column ", "char ", "exception")
                ):
                    final_response = "I couldn't complete this task right now. Please try again."
                    error_message = final_response
        except Exception as exc:
            logger.exception("Task pipeline failed for task_id=%s", task_id)
            status_val = "failed"
            mode_val = "automation"
            final_response = "Something went wrong while running this task. Please try again."
            plan_steps = []
            action_logs = []
            generated_file = None
            suggestions = []
            collected_count = 0
            error_message = "Task could not be completed. Please try again."
        finally:
            active_task_controller.unregister(task_id)

        async with session_factory() as session:
            result = await session.execute(select(Task).where(Task.id == task_id))
            task = result.scalar_one_or_none()
            if task:
                task.status = status_val
                task.plan_steps = plan_steps
                task.action_logs = action_logs
                task.final_response = final_response
                task.generated_file = generated_file
                task.error_message = error_message
                await session.commit()

        await ws_manager.send_to_ui(
            user_id,
            {
                "type": "task_completed",
                "task_id": task_id,
                "status": status_val,
                "mode": mode_val,
                "final_response": final_response,
                "plan_steps": plan_steps,
                "action_logs": action_logs,
                "generated_file": generated_file,
                "suggestions": suggestions,
                "collected_count": collected_count,
            },
        )


task_service = TaskService()
