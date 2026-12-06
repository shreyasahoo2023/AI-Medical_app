"""Google Gemini Vision adapter for structured visual and text generation."""

import asyncio
import json
from abc import ABC, abstractmethod
from typing import TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.logging import get_logger

SchemaT = TypeVar("SchemaT", bound=BaseModel)
logger = get_logger("ai_medical.vision")


class ProviderNotConfiguredError(RuntimeError):
    """Raised when the Gemini API key is not configured."""


class ProviderExecutionError(RuntimeError):
    """Raised when a Gemini request fails or times out."""


class BaseVisionProvider(ABC):
    """Interface implemented by the Google Gemini provider and test doubles."""

    provider_name: str
    model_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return whether the provider has required credentials."""

    @abstractmethod
    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        """Pass original visual data to the model and validate its structured response."""

    @abstractmethod
    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        """Generate structured text without a visual input."""


class GeminiVisionProvider(BaseVisionProvider):
    """Google GenAI SDK provider. No OCR engine or non-Gemini fallback is used."""

    provider_name = "gemini"
    _FALLBACK_MODELS = (
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
    )

    def __init__(self, settings: Settings) -> None:
        self._api_keys = settings.gemini_key_pool
        self.model_name = settings.vision_model
        self.last_used_provider = self.provider_name
        self.last_used_model = self.model_name
        self._timeout = float(settings.vision_timeout_seconds)

    def is_configured(self) -> bool:
        return bool(self._api_keys)

    def candidate_models(self) -> list[str]:
        return list(dict.fromkeys([self.model_name, *self._FALLBACK_MODELS]))

    def _build_client(self, api_key: str) -> genai.Client:
        timeout_ms = int(min(self._timeout, 25.0) * 1000)
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )

    async def _generate_validated_json(
        self,
        prompt: str,
        schema: type[SchemaT],
        image_part: types.Part | None = None,
    ) -> SchemaT:
        if not self.is_configured():
            raise ProviderNotConfiguredError(
                "GEMINI_API_KEY is not set. Add it to backend/.env or use a server-side backup key."
            )

        schema_json = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        full_prompt = (
            f"{prompt}\n\nReturn strictly valid JSON (no markdown fences) matching this JSON Schema:\n"
            f"{schema_json}"
        )
        contents = [image_part, full_prompt] if image_part is not None else full_prompt
        last_exc: Exception | None = None

        for key_idx, api_key in enumerate(self._api_keys):
            client = self._build_client(api_key)
            for model_id in self.candidate_models():
                def sync_call(active_model: str = model_id, active_client: genai.Client = client) -> str:
                    response = active_client.models.generate_content(
                        model=active_model,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            temperature=0.1,
                            response_mime_type="application/json",
                        ),
                    )
                    if not response.text:
                        raise ProviderExecutionError("Gemini returned an empty response.")
                    return response.text

                try:
                    raw_json = await asyncio.wait_for(
                        asyncio.to_thread(sync_call),
                        timeout=self._timeout,
                    )
                    parsed = schema.model_validate_json(raw_json)
                    self.last_used_model = model_id
                    return parsed
                except genai_errors.APIError as exc:
                    last_exc = exc
                    status_code = getattr(exc, "code", None)
                    logger.warning(
                        "Gemini key#%d model %s returned APIError (%s)",
                        key_idx + 1,
                        model_id,
                        status_code,
                    )
                    if status_code in (401, 403, 429):
                        break
                    if status_code not in (404, 500, 503, 504):
                        raise ProviderExecutionError(
                            f"Gemini request failed (HTTP {status_code})."
                        ) from exc
                except (asyncio.TimeoutError, TimeoutError, ValidationError) as exc:
                    last_exc = exc
                    logger.warning(
                        "Gemini model %s timed out or returned invalid JSON.",
                        model_id,
                    )
                except ProviderExecutionError:
                    raise
                except Exception as exc:
                    last_exc = exc
                    logger.warning("Gemini request failed on %s: %s", model_id, type(exc).__name__)
                    raise ProviderExecutionError(
                        f"Gemini Vision request failed: {type(exc).__name__}"
                    ) from exc

        status_code = getattr(last_exc, "code", None)
        if status_code in (401, 403):
            raise ProviderExecutionError(
                "Gemini API key was rejected (HTTP 401/403). Check server credentials."
            ) from last_exc
        raise ProviderExecutionError(
            "All configured Gemini models or keys were unavailable or quota-limited."
        ) from last_exc

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        return await self._generate_validated_json(prompt, schema, image_part)

    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        return await self._generate_validated_json(prompt, schema)


def get_vision_provider(
    settings: Settings,
    override: str | None = None,
) -> BaseVisionProvider:
    """Return only Gemini; reject provider overrides that could bypass that policy."""
    selected = (override or settings.vision_provider or "gemini").strip().lower()
    if selected != "gemini":
        raise ValueError("Google Gemini Vision is the only supported document AI provider.")
    return GeminiVisionProvider(settings)
