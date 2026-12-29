"""Pydantic schemas for tasks, approvals, and voice transcription."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class TaskCreateRequest(BaseModel):
    """Payload to start a new browser automation task."""

    command_text: str = Field(..., min_length=1, max_length=2000)
    input_mode: Literal["text", "voice"] = "text"
    target_tab_id: Optional[int] = None


class ApprovalDecisionRequest(BaseModel):
    """User's approval or rejection for a sensitive browser action."""

    approval_id: str
    approved: bool
    note: Optional[str] = None


class TaskResponse(BaseModel):
    """Serialized task record returned to the frontend."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    command_text: str
    input_mode: str
    status: str
    plan_steps: List[Dict[str, Any]]
    action_logs: List[Dict[str, Any]]
    final_response: Optional[str] = None
    generated_file: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class VoiceTranscribeResponse(BaseModel):
    """Transcription result from Groq Whisper STT."""

    text: str
    provider: str = "groq-whisper"


class QuickAskRequest(BaseModel):
    """Lightweight info/suggestion query independent of active browser tasks."""

    query: str = Field(..., min_length=1, max_length=1000)


class QuickAskResponse(BaseModel):
    """Instant answer and follow-up suggestions from Pisuke."""

    answer: str
    suggestions: List[Dict[str, Any]] = Field(default_factory=list)


class TaskModifyRequest(BaseModel):
    """Mid-task instruction modification payload."""

    instruction: str = Field(..., min_length=1, max_length=1500)
