"""Task, approval, and voice transcription API routes + UI WebSocket."""

from typing import List

from fastapi import APIRouter, Depends, File, Query, UploadFile, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.task_controller import (
    create_task_controller,
    get_task_controller,
    list_tasks_controller,
    submit_approval_controller,
    transcribe_voice_controller,
)
from app.core.security import decode_access_token, get_current_user_id
from app.core.websocket_manager import ws_manager
from app.database.database import get_db
from app.schemas.task_schema import (
    ApprovalDecisionRequest,
    TaskCreateRequest,
    TaskResponse,
    VoiceTranscribeResponse,
)

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreateRequest,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    """Create and start a new AI browser task."""
    return await create_task_controller(db=db, user_id=user_id, payload=payload)


@router.get("", response_model=List[TaskResponse])
async def list_tasks(
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> List[TaskResponse]:
    """List recent tasks for the authenticated user."""
    return await list_tasks_controller(db=db, user_id=user_id)


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    """Get a single task by ID."""
    return await get_task_controller(db=db, user_id=user_id, task_id=task_id)


@router.post("/approval")
async def submit_approval(
    payload: ApprovalDecisionRequest,
    _user_id: int = Depends(get_current_user_id),
) -> dict:
    """Approve or reject a pending sensitive browser step."""
    return submit_approval_controller(payload=payload)


@router.post("/voice/transcribe", response_model=VoiceTranscribeResponse)
async def transcribe_voice(
    file: UploadFile = File(...),
    _user_id: int = Depends(get_current_user_id),
) -> VoiceTranscribeResponse:
    """Transcribe spoken audio using free-tier Groq Whisper STT."""
    return await transcribe_voice_controller(file=file)


@router.websocket("/ws")
async def task_ui_websocket(
    websocket: WebSocket,
    token: str = Query(...),
) -> None:
    """Authenticated WebSocket streaming task progress and browser previews to React."""
    try:
        claims = decode_access_token(token)
        user_id = int(claims["sub"])
    except Exception:
        await websocket.close(code=1008)
        return

    await ws_manager.connect_ui(user_id=user_id, websocket=websocket)
    try:
        while True:
            # Keep the connection alive and ignore client heartbeat pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_ui(user_id=user_id, websocket=websocket)
