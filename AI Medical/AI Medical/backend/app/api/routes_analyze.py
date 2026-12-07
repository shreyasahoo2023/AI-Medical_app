"""Multimodal document analysis routes sharing one unified validation/pipeline helper."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.analysis import AnalysisResultResponse, SourceDocumentSection
from app.services.analysis_pipeline import run_document_analysis
from app.services.upload_validator import validate_upload_bytes
from app.services.reminder_service import create_analysis_notification
from app.services.vision_adapter import (
    BaseVisionProvider,
    ProviderRateLimitError,
    ProviderExecutionError,
    ProviderNotConfiguredError,
    get_vision_provider,
)

router = APIRouter(tags=["Analyze"])


def resolve_vision_provider(settings: Settings = Depends(get_settings)) -> BaseVisionProvider:
    """FastAPI dependency allowing clean test overrides of the AI provider."""
    return get_vision_provider(settings)


def _select_provider(
    default_provider: BaseVisionProvider,
    settings: Settings,
    requested_provider: str | None,
) -> BaseVisionProvider:
    """Use only the server-configured Gemini provider."""
    if default_provider.provider_name == "mock":
        return default_provider
    if requested_provider and requested_provider.strip().lower() != "gemini":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Gemini Vision is the only supported document AI provider.",
        )
    if requested_provider:
        return get_vision_provider(settings, override="gemini")
    return default_provider


async def _execute_analysis(
    file: UploadFile,
    document_type: str,
    language: str,
    user: AuthenticatedUser,
    settings: Settings,
    provider: BaseVisionProvider,
    vision_provider: str | None = None,
    image_only: bool = False,
) -> AnalysisResultResponse:
    active_provider = _select_provider(provider, settings, vision_provider)
    raw_bytes = await file.read()
    validated = validate_upload_bytes(
        data=raw_bytes,
        filename=file.filename,
        declared_mime=file.content_type,
        settings=settings,
    )
    if image_only and validated.kind != "image":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Medical drawing analysis accepts image files only (JPG, PNG, or WEBP).",
        )

    try:
        result = await run_document_analysis(
            upload=validated,
            requested_document_type=document_type,
            target_language=language,
            user_id=user.user_id,
            settings=settings,
            provider=active_provider,
        )
        create_analysis_notification(user.user_id, result.analysis_id)
        return result
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "vision_provider_not_configured",
                "message": str(exc),
                "validated_document": {
                    "document_id": validated.document_id,
                    "filename": validated.filename,
                    "detected_mime": validated.detected_mime,
                    "page_count": validated.page_count,
                },
            },
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "error": "vision_provider_error",
                "message": str(exc),
            },
        ) from exc


@router.post("/api/analyze/drawing", response_model=AnalysisResultResponse)
@limiter.limit("20/minute")
async def analyze_medical_drawing(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze a hand-drawn medical image and return a structured, non-diagnostic explanation."""
    return await _execute_analysis(
        file,
        "Medical Drawing",
        language,
        user,
        settings,
        provider,
        vision_provider,
        image_only=True,
    )


@router.post("/api/analyze/auto", response_model=AnalysisResultResponse)
@router.post("/analyze", response_model=AnalysisResultResponse, include_in_schema=False)
@limiter.limit("30/minute")
async def analyze_auto(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    file: UploadFile = File(...),
    document_type: str = Form("Medical Report"),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Auto-classify and analyze a medical report, prescription, or diagram."""
    return await _execute_analysis(
        file, document_type, language, user, settings, provider, vision_provider
    )


@router.post("/api/analyze/report", response_model=AnalysisResultResponse)
@limiter.limit("30/minute")
async def analyze_report(
    request: Request,  # noqa: ARG001
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze a printed medical/lab report."""
    return await _execute_analysis(
        file, "Medical Report", language, user, settings, provider, vision_provider
    )


@router.post("/api/analyze/prescription", response_model=AnalysisResultResponse)
@limiter.limit("30/minute")
async def analyze_prescription(
    request: Request,  # noqa: ARG001
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze a handwritten prescription with two-pass verification."""
    return await _execute_analysis(
        file, "Prescription", language, user, settings, provider, vision_provider
    )


@router.post("/api/analyze/diagram", response_model=AnalysisResultResponse)
@limiter.limit("30/minute")
async def analyze_diagram(
    request: Request,  # noqa: ARG001
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze medical diagrams, labels, arrows, and annotations."""
    return await _execute_analysis(
        file, "Diagram", language, user, settings, provider, vision_provider
    )


@router.post("/api/analyze/batch", response_model=AnalysisResultResponse)
@limiter.limit("10/minute")
async def analyze_multiple_documents(
    request: Request,  # noqa: ARG001
    files: list[UploadFile] = File(...),
    document_type: str = Form("Medical Report"),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze related documents together and retain each document as a distinct source section."""
    if not files:
        raise HTTPException(status_code=400, detail="At least one document is required.")
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="A maximum of 10 documents may be uploaded together.")

    merged_tests = []
    merged_medicines = []
    merged_diagrams = []
    merged_tables = []
    merged_followups = []
    merged_warnings = []
    source_sections = []

    combined: AnalysisResultResponse | None = None
    for document_index, upload in enumerate(files):
        result = await _execute_analysis(
            upload,
            document_type,
            language,
            user,
            settings,
            provider,
            vision_provider,
        )
        if combined is None:
            combined = result

        filename = upload.filename or f"document-{document_index + 1}"
        for test in result.tests:
            copied = test.model_copy(update={
                "source_filename": filename,
                "document_index": document_index,
            })
            merged_tests.append(copied)
        for medicine in result.medicines:
            copied = medicine.model_copy(update={
                "source_filename": filename,
                "document_index": document_index,
            })
            merged_medicines.append(copied)
        for diagram in result.diagrams:
            copied = diagram.model_copy(update={
                "source_filename": filename,
                "document_index": document_index,
            })
            merged_diagrams.append(copied)
        merged_tables.extend(result.tables)
        for follow_up in result.follow_up_instructions:
            merged_followups.append(
                follow_up.model_copy(update={"document_index": document_index})
            )

        merged_warnings.extend(result.warnings)
        source_sections.append(SourceDocumentSection(
            document_index=document_index,
            document_id=result.analysis_id,
            filename=filename,
            detected_mime=upload.content_type or "application/octet-stream",
            document_type=result.document_type,
            page_count=result.page_count,
            quality_summary=result.quality_summary,
            pages=result.pages,
            metadata=result.metadata,
            tests=result.tests,
            medicines=result.medicines,
            diagrams=result.diagrams,
            tables=result.tables,
            follow_up_instructions=result.follow_up_instructions,
            summary=result.summary,
            warnings=result.warnings,
        ))

    combined.page_count = sum(section.page_count for section in source_sections)
    combined.tests = merged_tests
    combined.medicines = merged_medicines
    combined.diagrams = merged_diagrams
    combined.tables = merged_tables
    combined.follow_up_instructions = merged_followups
    combined.warnings = list(dict.fromkeys(merged_warnings))
    combined.source_documents = source_sections
    if len(source_sections) > 1:
        combined.document_type = "mixed"
        combined.summary = (
            f"Combined analysis of {len(source_sections)} uploaded documents: "
            + "; ".join(
                f"{section.filename}: {section.summary}" for section in source_sections
            )
        )
    return combined
