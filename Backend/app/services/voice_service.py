"""Free-tier voice transcription service powered by Groq Whisper."""

from fastapi import HTTPException, UploadFile, status
from groq import AsyncGroq

from app.core.config import get_settings
from app.schemas.task_schema import VoiceTranscribeResponse


class VoiceService:
    """Transcribes uploaded audio clips using Groq's Whisper API."""

    async def transcribe_audio(self, file: UploadFile) -> VoiceTranscribeResponse:
        """Send recorded audio bytes to Groq Whisper and return transcribed text."""
        settings = get_settings()
        if not settings.GROQ_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GROQ_API_KEY is not configured for voice transcription.",
            )

        audio_bytes = await file.read()
        if not audio_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty.",
            )

        client = AsyncGroq(api_key=settings.GROQ_API_KEY)
        filename = file.filename or "recording.webm"
        transcription = await client.audio.transcriptions.create(
            file=(filename, audio_bytes),
            model=settings.GROQ_WHISPER_MODEL,
            response_format="text",
        )
        return VoiceTranscribeResponse(text=str(transcription).strip())


voice_service = VoiceService()
