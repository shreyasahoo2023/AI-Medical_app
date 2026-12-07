"""Grounded translation, document chatbot, and user-owned analysis history routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form, status

from app.api.routes_analyze import _select_provider, resolve_vision_provider
from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.analysis import AnalysisResultResponse
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    HistoryEntry,
    TranslateRequest,
    TranslateResponse,
    UiTranslateRequest,
    UiTranslateResponse,
)
from app.schemas.voice import (
    VoiceExplainRequest,
    VoiceExplainResponse,
    VoiceExplainSelectedRequest,
    VoiceExplainSelectedResponse,
)
from app.services.chat_service import answer_document_question
from app.services.storage_service import (
    delete_analysis_record,
    get_analysis_record,
    list_user_history,
)
from app.services.translation_service import translate_analysis, translate_ui_strings
from app.services.voice_service import (
    generate_full_voice_explanation,
    generate_selected_item_explanation,
    transcribe_voice_audio,
)
from app.services.vision_adapter import (
    BaseVisionProvider,
    ProviderRateLimitError,
    ProviderExecutionError,
    ProviderNotConfiguredError,
)

router = APIRouter(prefix="/api", tags=["Insights & History"])


@router.post("/translate", response_model=TranslateResponse)
@limiter.limit("30/minute")
async def translate_document_explanations(
    request: Request,  # noqa: ARG001
    body: TranslateRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> TranslateResponse:
    """Translate validated explanations while preserving original medicine names/units."""
    active_provider = _select_provider(
        provider, settings, body.vision_provider
    )
    try:
        return await translate_analysis(
            analysis=body.analysis,
            target_language=body.target_language,
            provider=active_provider,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post("/translate-ui", response_model=UiTranslateResponse)
@limiter.limit("30/minute")
async def translate_ui_labels(
    request: Request,  # noqa: ARG001
    body: UiTranslateRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> UiTranslateResponse:
    """Translate batches of frontend labels into the user's selected language."""
    active_provider = _select_provider(provider, settings, body.vision_provider)
    try:
        strings = await translate_ui_strings(
            strings=body.strings,
            target_language=body.target_language,
            provider=active_provider,
        )
        lang_code = body.target_language.strip().lower()
        return UiTranslateResponse(
            target_language=body.target_language,
            target_language_code=lang_code,
            strings=strings,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("30/minute")
async def chat_with_document(
    request: Request,  # noqa: ARG001
    body: ChatRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> ChatResponse:
    """Answer document questions grounded strictly in validated extracted JSON."""
    active_provider = _select_provider(
        provider, settings, body.vision_provider
    )
    try:
        return await answer_document_question(
            analysis=body.analysis_context,
            question=body.question,
            language=body.language,
            provider=active_provider,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/voice/explain", response_model=VoiceExplainResponse)
@limiter.limit("30/minute")
async def explain_document_by_voice(
    request: Request,  # noqa: ARG001
    body: VoiceExplainRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> VoiceExplainResponse:
    """Generate a segmented, safety-checked spoken explanation of the full analysis."""
    active_provider = _select_provider(
        provider, settings, body.vision_provider
    )
    try:
        return await generate_full_voice_explanation(
            analysis=body.analysis_context,
            language=body.language,
            provider=active_provider,
            document_filter=body.document_filter,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/voice/explain-selected", response_model=VoiceExplainSelectedResponse)
@limiter.limit("45/minute")
async def explain_selected_item_by_voice(
    request: Request,  # noqa: ARG001
    body: VoiceExplainSelectedRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> VoiceExplainSelectedResponse:
    """Explain only the exact medical item selected in the React findings view."""
    active_provider = _select_provider(
        provider, settings, body.vision_provider
    )
    try:
        return await generate_selected_item_explanation(body, active_provider)
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/voice/transcribe")
@limiter.limit("20/minute")
async def transcribe_voice_question(
    request: Request,  # noqa: ARG001
    audio: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
):
    """Transcribe browser microphone audio with Gemini; browser dictation remains a frontend fallback."""
    active_provider = _select_provider(
        provider, settings, vision_provider
    )
    try:
        return await transcribe_voice_audio(
            audio_bytes=await audio.read(),
            mime_type=audio.content_type or "audio/webm",
            language=language,
            provider=active_provider,
        )
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except (ProviderNotConfiguredError, ProviderExecutionError, ValueError) as exc:
        status_code = 400 if isinstance(exc, ValueError) else (503 if isinstance(exc, ProviderNotConfiguredError) else 502)
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.get("/history", response_model=list[HistoryEntry])
async def get_analysis_history(
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[HistoryEntry]:
    """List saved analyses owned by the current authenticated user or guest."""
    return list_user_history(user_id=user.user_id)


@router.get("/results/{analysis_id}", response_model=AnalysisResultResponse)
async def get_single_result(
    analysis_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> AnalysisResultResponse:
    """Fetch a stored analysis strictly checking resource ownership."""
    record = get_analysis_record(analysis_id=analysis_id, user_id=user.user_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis result not found for this user.",
        )
    return record


@router.delete("/documents/{analysis_id}")
async def delete_document_and_analysis(
    analysis_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Delete an analysis owned by the current user."""
    deleted = delete_analysis_record(analysis_id=analysis_id, user_id=user.user_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document/analysis not found for this user.",
        )
    return {"deleted": True, "analysis_id": analysis_id}
