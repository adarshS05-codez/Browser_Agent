"""Task controller: thin HTTP-to-service adapter with zero business logic."""

from typing import List

from fastapi import UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.task_schema import (
    ApprovalDecisionRequest,
    QuickAskRequest,
    QuickAskResponse,
    TaskCreateRequest,
    TaskModifyRequest,
    TaskResponse,
    VoiceTranscribeResponse,
)
from app.services.approval_service import approval_service
from app.services.task_service import task_service
from app.services.voice_service import voice_service


async def create_task_controller(
    db: AsyncSession, user_id: int, payload: TaskCreateRequest
) -> TaskResponse:
    """Delegate task creation and scheduling to TaskService."""
    return await task_service.create_and_start_task(
        db=db, user_id=user_id, payload=payload
    )


async def list_tasks_controller(
    db: AsyncSession, user_id: int
) -> List[TaskResponse]:
    """Delegate task history listing to TaskService."""
    return await task_service.list_user_tasks(db=db, user_id=user_id)


async def get_task_controller(
    db: AsyncSession, user_id: int, task_id: int
) -> TaskResponse:
    """Delegate single task lookup to TaskService."""
    return await task_service.get_task(db=db, user_id=user_id, task_id=task_id)


def submit_approval_controller(payload: ApprovalDecisionRequest) -> dict:
    """Delegate approval decision handling to ApprovalService."""
    return approval_service.submit_decision(payload=payload)


async def transcribe_voice_controller(file: UploadFile) -> VoiceTranscribeResponse:
    """Delegate audio transcription to VoiceService."""
    return await voice_service.transcribe_audio(file=file)


def download_task_file_controller(user_id: int, filename: str) -> FileResponse:
    """Delegate generated report file lookup to TaskService and stream it."""
    file_path = task_service.get_downloadable_file(user_id=user_id, filename=filename)
    return FileResponse(path=str(file_path), filename=file_path.name)


async def quick_ask_controller(payload: QuickAskRequest) -> QuickAskResponse:
    """Delegate instant info/suggestion queries to TaskService."""
    return await task_service.quick_ask(query=payload.query)


async def pause_task_controller(db: AsyncSession, user_id: int, task_id: int) -> dict:
    """Delegate pausing an active task to TaskService."""
    return await task_service.pause_task(db=db, user_id=user_id, task_id=task_id)


async def resume_task_controller(db: AsyncSession, user_id: int, task_id: int) -> dict:
    """Delegate resuming a paused task to TaskService."""
    return await task_service.resume_task(db=db, user_id=user_id, task_id=task_id)


async def stop_task_controller(db: AsyncSession, user_id: int, task_id: int) -> dict:
    """Delegate stopping an active or orphaned task to TaskService."""
    return await task_service.stop_task(db=db, user_id=user_id, task_id=task_id)


async def modify_task_controller(
    user_id: int, task_id: int, payload: TaskModifyRequest
) -> dict:
    """Delegate live mid-task modification to TaskService."""
    return await task_service.modify_task(
        user_id=user_id, task_id=task_id, instruction=payload.instruction
    )
