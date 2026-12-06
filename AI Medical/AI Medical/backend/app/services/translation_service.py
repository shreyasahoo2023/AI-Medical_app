"""Grounded explanation translation preserving exact medicine names, values, and units."""

import json

from pydantic import BaseModel, Field

from app.prompts.medical_prompts import GROUNDED_TRANSLATION_PROMPT
from app.schemas.analysis import AnalysisResultResponse
from app.schemas.chat import TranslateResponse
from app.services.safety_service import enforce_safe_output_text
from app.services.vision_adapter import (
    BaseVisionProvider,
    ProviderNotConfiguredError,
)

LANGUAGE_LABELS = {
    "en": "English",
    "hi": "Hindi",
    "bn": "Bengali",
    "te": "Telugu",
    "ta": "Tamil",
    "mr": "Marathi",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
    "pa": "Punjabi",
    "or": "Odia",
    "as": "Assamese",
    "ur": "Urdu",
    "ne": "Nepali",
    "sa": "Sanskrit",
    "mai": "Maithili",
    "kok": "Konkani",
    "sd": "Sindhi",
    "ks": "Kashmiri",
    "mni": "Manipuri",
    "doi": "Dogri",
    "brx": "Bodo",
    "sat": "Santali",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "ru": "Russian",
    "ar": "Arabic",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "tr": "Turkish",
    "vi": "Vietnamese",
    "id": "Indonesian",
    "th": "Thai",
    "nl": "Dutch",
    "pl": "Polish",
    "uk": "Ukrainian",
    "fa": "Persian",
    "he": "Hebrew",
    "sw": "Swahili",
    "ro": "Romanian",
    "el": "Greek",
    "cs": "Czech",
    "hu": "Hungarian",
    "sv": "Swedish",
    "da": "Danish",
    "fi": "Finnish",
    "no": "Norwegian",
}
_NAME_TO_CODE = {name.lower(): code for code, name in LANGUAGE_LABELS.items()}

VERIFIED_DISCLAIMERS = {
    "en": (
        "Informational assistance only. Does not diagnose diseases, prescribe "
        "medicines, or alter medication dosages. Verify unclear details with a "
        "qualified healthcare professional."
    ),
    "bn": (
        "এটি শুধুমাত্র তথ্যমূলক সহায়তার জন্য। এটি কোনো রোগ নির্ণয় করে না, কোনো "
        "ওষুধের পরামর্শ দেয় না বা ওষুধের মাত্রা পরিবর্তন করে না। যেকোনো অস্পষ্ট তথ্য "
        "একজন যোগ্য চিকিৎসক বা ফার্মাসিস্টের সাথে যাচাই করুন।"
    ),
    "hi": (
        "यह केवल जानकारी के लिए सहायता है। यह न तो बीमारी का निदान करता है, न ही "
        "दवा लिखता है और न ही दवा की खुराक बदलता है। किसी भी अस्पष्ट विवरण की पुष्टि "
        "योग्य डॉक्टर या फार्मासिस्ट से करें।"
    ),
}


class _TranslatedPayload(BaseModel):
    translated_summary: str
    test_explanations: list[str] = Field(default_factory=list)
    medicine_explanations: list[str] = Field(default_factory=list)
    diagram_descriptions: list[str] = Field(default_factory=list)
    translated_complaints: list[str] = Field(default_factory=list)
    translated_advised_tests: list[str] = Field(default_factory=list)
    translated_abbreviation_notes: list[list[str]] = Field(default_factory=list)
    translated_medicine_categories: list[str | None] = Field(default_factory=list)
    translated_medicine_instructions: list[str | None] = Field(default_factory=list)
    translated_disclaimer: str = ""
    preserved_notice: str = ""
    translated_warnings: list[str] = Field(default_factory=list)


class _UiTranslatedPayload(BaseModel):
    strings: dict[str, str]


def _resolve_language(target_language: str) -> tuple[str, str]:
    raw = (target_language or "en").strip()
    low = raw.lower()
    if low in LANGUAGE_LABELS:
        return low, LANGUAGE_LABELS[low]
    if low in _NAME_TO_CODE:
        code = _NAME_TO_CODE[low]
        return code, LANGUAGE_LABELS[code]
    return low, raw


def _preserved_response(
    analysis: AnalysisResultResponse,
    target_language: str,
    target_language_code: str,
    preserved_notice: str | None = None,
) -> TranslateResponse:
    kwargs: dict = {}
    if preserved_notice:
        kwargs["preserved_notice"] = preserved_notice
    return TranslateResponse(
        target_language=target_language,
        target_language_code=target_language_code,
        translated_summary=analysis.summary,
        test_explanations=[t.explanation for t in analysis.tests],
        medicine_explanations=[m.explanation for m in analysis.medicines],
        diagram_descriptions=[d.educational_description for d in analysis.diagrams],
        translated_complaints=list(analysis.metadata.chief_complaints),
        translated_advised_tests=list(analysis.metadata.advised_tests),
        translated_abbreviation_notes=[list(m.abbreviation_notes) for m in analysis.medicines],
        translated_medicine_categories=[m.category for m in analysis.medicines],
        translated_medicine_instructions=[m.instructions for m in analysis.medicines],
        translated_disclaimer=VERIFIED_DISCLAIMERS.get(
            target_language_code, analysis.disclaimer
        ),
        translated_warnings=list(analysis.warnings),
        **kwargs,
    )


async def translate_analysis(
    analysis: AnalysisResultResponse,
    target_language: str,
    provider: BaseVisionProvider,
) -> TranslateResponse:
    """Translate validated explanations while keeping numbers, units, and medicine names intact."""
    lang_code, lang_name = _resolve_language(target_language)

    if lang_code == "en":
        return _preserved_response(analysis, "English", "en")

    if not provider.is_configured():
        raise ProviderNotConfiguredError(
            "No Vision/LLM provider is configured for multilingual translation."
        )
    payload = {
        "summary": analysis.summary,
        "test_explanations": [t.explanation for t in analysis.tests],
        "medicine_explanations": [m.explanation for m in analysis.medicines],
        "diagram_descriptions": [d.educational_description for d in analysis.diagrams],
        "chief_complaints": list(analysis.metadata.chief_complaints),
        "advised_tests": list(analysis.metadata.advised_tests),
        "abbreviation_notes": [list(m.abbreviation_notes) for m in analysis.medicines],
        "medicine_categories": [m.category for m in analysis.medicines],
        "medicine_instructions": [m.instructions for m in analysis.medicines],
        "disclaimer": analysis.disclaimer,
        "warnings": [
            *(analysis.warnings or []),
            *(analysis.quality_summary.warnings or []),
        ],
        "preserved_notice": (
            "Original medicine names, numeric values, and clinical units are preserved verbatim."
        ),
    }

    prompt = (
        GROUNDED_TRANSLATION_PROMPT.format(target_language=lang_name)
        + "\n\nValidated JSON to translate:\n"
        + json.dumps(payload, ensure_ascii=False)
    )

    result = await provider.generate_structured_text(prompt, _TranslatedPayload)

    return TranslateResponse(
        target_language=lang_name,
        target_language_code=lang_code,
        translated_summary=enforce_safe_output_text(result.translated_summary),
        test_explanations=[enforce_safe_output_text(x) for x in result.test_explanations],
        medicine_explanations=[
            enforce_safe_output_text(x) for x in result.medicine_explanations
        ],
        diagram_descriptions=[
            enforce_safe_output_text(x) for x in result.diagram_descriptions
        ],
        translated_complaints=[
            enforce_safe_output_text(x) for x in result.translated_complaints if x
        ],
        translated_advised_tests=[
            enforce_safe_output_text(x) for x in result.translated_advised_tests if x
        ],
        translated_abbreviation_notes=[
            [enforce_safe_output_text(n) for n in notes if n]
            for notes in result.translated_abbreviation_notes
        ],
        translated_medicine_categories=[
            enforce_safe_output_text(c) if c else None
            for c in result.translated_medicine_categories
        ],
        translated_medicine_instructions=[
            enforce_safe_output_text(instr) if instr else None
            for instr in result.translated_medicine_instructions
        ],
        translated_disclaimer=(
            VERIFIED_DISCLAIMERS.get(lang_code)
            or (
                enforce_safe_output_text(result.translated_disclaimer)
                if result.translated_disclaimer
                else None
            )
        ),
        translated_warnings=[
            enforce_safe_output_text(warning)
            for warning in result.translated_warnings
            if warning
        ],
        **(
            {"preserved_notice": enforce_safe_output_text(result.preserved_notice)}
            if result.preserved_notice
            else {}
        ),
    )


async def translate_ui_strings(
    strings: dict[str, str],
    target_language: str,
    provider: BaseVisionProvider,
) -> dict[str, str]:
    """Translate user-interface labels into the selected language using Gemini."""
    lang_code, lang_name = _resolve_language(target_language)
    if lang_code == "en":
        return dict(strings)
    if not provider.is_configured():
        raise ProviderNotConfiguredError(
            "No Vision/LLM provider is configured for multilingual UI translation."
        )

    prompt = (
        "Translate every UI label into natural "
        f"{lang_name}. Preserve keys exactly and keep medical names, numbers, "
        "clinical units, placeholders, and HTML-free text unchanged. "
        "Do not diagnose or add medical advice. "
        "Return only the same JSON object shape under `strings`.\n\n"
        + json.dumps({"strings": strings}, ensure_ascii=False)
    )
    result = await provider.generate_structured_text(prompt, _UiTranslatedPayload)
    translated: dict[str, str] = {}
    for key in strings:
        value = result.strings.get(key)
        translated[key] = enforce_safe_output_text(value) if value else strings[key]
    return translated
