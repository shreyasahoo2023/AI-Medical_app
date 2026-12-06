"""AI Medical Voice Assistant audio transcription & neural speech synthesis endpoints."""

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.routes_analyze import _select_provider, resolve_vision_provider
from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.voice import VoiceTranscribeResponse
from app.services.vision_adapter import (
    BaseVisionProvider,
    ProviderExecutionError,
    ProviderNotConfiguredError,
)
from app.services.voice_service import synthesize_speech_mp3, transcribe_voice_audio

router = APIRouter(prefix="/api/voice", tags=["Voice Assistant"])


class VoiceSynthesizeRequest(BaseModel):
    """Request payload for natural neural speech synthesis."""

    text: str = Field(min_length=1, max_length=2500)
    language: str = Field(default="en", min_length=2, max_length=40)


@router.post("/synthesize")
@limiter.limit("90/minute")
async def synthesize_voice_audio(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    body: VoiceSynthesizeRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    """Return natural neural speech MP3 audio in the selected language."""
    try:
        mp3_bytes = await synthesize_speech_mp3(body.text, body.language)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Neural voice synthesis unavailable ({type(exc).__name__}).",
        ) from exc

    return Response(
        content=mp3_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/transcribe", response_model=VoiceTranscribeResponse)
@limiter.limit("30/minute")
async def transcribe_voice_question(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    audio: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    x_gemini_api_key: str | None = Header(default=None),
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> VoiceTranscribeResponse:
    """Transcribe recorded user audio into text for interactive voice Q&A."""
    raw_bytes = await audio.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Audio recording is empty.",
        )
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Audio recording exceeds 10 MB limit.",
        )

    active_provider = _select_provider(
        provider, settings, vision_provider, x_gemini_api_key
    )
    try:
        return await transcribe_voice_audio(
            audio_bytes=raw_bytes,
            mime_type=audio.content_type or "audio/webm",
            language=language,
            provider=active_provider,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
