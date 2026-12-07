
"""Google Gemini Vision adapter for structured visual and text generation."""

import asyncio
import hashlib
import json
import threading
import time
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

_MODEL_CACHE_TTL_SECONDS = 300
_MODEL_CACHE: dict[str, tuple[float, tuple[str, ...]]] = {}
_MODEL_CACHE_LOCK = threading.Lock()


class ProviderNotConfiguredError(RuntimeError):
    """Raised when the Gemini API key is not configured."""


class ProviderExecutionError(RuntimeError):
    """Raised when a Gemini request fails or times out."""


class ProviderRateLimitError(ProviderExecutionError):
    """Raised when all configured Gemini keys are rate-limited."""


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

    def __init__(self, settings: Settings) -> None:
        self._api_keys = settings.gemini_key_pool
        self._configured_model = settings.vision_model.strip()
        self.model_name = (
            self._configured_model
            or "auto (available Gemini Flash model)"
        )
        self.last_used_provider = self.provider_name
        self.last_used_model = self.model_name
        self._timeout = float(settings.vision_timeout_seconds)

    def is_configured(self) -> bool:
        return bool(self._api_keys)

    def candidate_models(
        self,
        client: genai.Client,
        api_key: str,
    ) -> list[str]:
        """Discover generation-capable Gemini Flash models for this API key."""

        cache_key = hashlib.sha256(
            api_key.encode("utf-8")
        ).hexdigest()

        now = time.monotonic()

        with _MODEL_CACHE_LOCK:
            cached = _MODEL_CACHE.get(cache_key)

            if (
                cached
                and now - cached[0] < _MODEL_CACHE_TTL_SECONDS
            ):
                available = list(cached[1])
            else:
                available = []

        if not available:
            discovered: list[str] = []

            for model in client.models.list():
                actions = {
                    action.lower()
                    for action in (model.supported_actions or [])
                }

                name = (model.name or "").removeprefix("models/")

                if name and "generatecontent" in actions:
                    discovered.append(name)

            available = list(dict.fromkeys(discovered))

            with _MODEL_CACHE_LOCK:
                _MODEL_CACHE[cache_key] = (
                    now,
                    tuple(available),
                )

        # If a model is explicitly configured, use only that model.
        if self._configured_model:
            configured = self._configured_model.removeprefix("models/")

            if configured not in available:
                raise ProviderExecutionError(
                    "VISION_MODEL is not currently available for this "
                    "Gemini API key or does not support generateContent. "
                    "Set it to an image-capable model listed by the "
                    "Google Gemini API."
                )

            return [configured]

        # Find all available Gemini Flash models.
        flash_models = [
            name
            for name in available
            if "flash" in name.lower()
        ]

        # Prefer Flash-Lite, then try other Flash models.
        flash_models.sort(
            key=lambda name: (
                0 if "flash-lite" in name.lower() else 1,
                len(name),
                name,
            )
        )

        if not flash_models:
            raise ProviderExecutionError(
                "No currently available Gemini Flash model supports "
                "generateContent for this API key."
            )

        # Return every candidate so the request can try the next model
        # if an earlier model returns 404 or another retryable error.
        return flash_models

    def _build_client(self, api_key: str) -> genai.Client:
        timeout_ms = int(min(self._timeout, 25.0) * 1000)

        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=timeout_ms
            ),
        )

    async def _generate_validated_json(
        self,
        prompt: str,
        schema: type[SchemaT],
        image_part: types.Part | None = None,
    ) -> SchemaT:

        if not self.is_configured():
            raise ProviderNotConfiguredError(
                "GEMINI_API_KEY is not set. Add it to backend/.env "
                "or use a server-side backup key."
            )

        schema_json = json.dumps(
            schema.model_json_schema(),
            separators=(",", ":"),
        )

        full_prompt = (
            f"{prompt}\n\n"
            "Return strictly valid JSON (no markdown fences) "
            "matching this JSON Schema:\n"
            f"{schema_json}"
        )

        contents = (
            [image_part, full_prompt]
            if image_part is not None
            else full_prompt
        )

        last_exc: Exception | None = None

        for key_idx, api_key in enumerate(self._api_keys):
            client = self._build_client(api_key)

            try:
                models = await asyncio.to_thread(
                    self.candidate_models,
                    client,
                    api_key,
                )

            except genai_errors.APIError as exc:
                last_exc = exc
                status_code = getattr(exc, "code", None)

                logger.warning(
                    "Gemini model discovery failed for key#%d (%s)",
                    key_idx + 1,
                    status_code,
                )

                if status_code in (401, 403, 429):
                    continue

                raise ProviderExecutionError(
                    f"Gemini model discovery failed (HTTP {status_code})."
                ) from exc

            except ProviderExecutionError:
                raise

            except Exception as exc:
                raise ProviderExecutionError(
                    f"Gemini model discovery failed: {type(exc).__name__}"
                ) from exc

            # Try each discovered model in priority order.
            for model_id in models:

                def sync_call(
                    active_model: str = model_id,
                    active_client: genai.Client = client,
                ) -> str:

                    response = active_client.models.generate_content(
                        model=active_model,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            temperature=0.1,
                            response_mime_type="application/json",
                        ),
                    )

                    if not response.text:
                        raise ProviderExecutionError(
                            "Gemini returned an empty response."
                        )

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

                    # Try another API key for authentication or quota errors.
                    if status_code in (401, 403, 429):
                        break

                    # Try the next model for these retryable errors.
                    if status_code not in (404, 500, 503, 504):
                        raise ProviderExecutionError(
                            f"Gemini request failed (HTTP {status_code})."
                        ) from exc

                except (
                    asyncio.TimeoutError,
                    TimeoutError,
                    ValidationError,
                ) as exc:
                    last_exc = exc

                    logger.warning(
                        "Gemini model %s timed out or returned invalid JSON.",
                        model_id,
                    )

                except ProviderExecutionError:
                    raise

                except Exception as exc:
                    last_exc = exc

                    logger.warning(
                        "Gemini request failed on %s: %s",
                        model_id,
                        type(exc).__name__,
                    )

                    raise ProviderExecutionError(
                        f"Gemini Vision request failed: {type(exc).__name__}"
                    ) from exc

        status_code = getattr(last_exc, "code", None)

        if status_code in (401, 403):
            raise ProviderExecutionError(
                "Gemini API key was rejected (HTTP 401/403). "
                "Check server credentials."
            ) from last_exc

        if status_code == 429:
            raise ProviderRateLimitError(
                "Gemini's free-tier request quota is currently limited. "
                "Please wait a minute and try again."
            ) from last_exc

        raise ProviderExecutionError(
            "The selected Gemini model or all configured API keys were unavailable."
        ) from last_exc

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:

        image_part = types.Part.from_bytes(
            data=image_bytes,
            mime_type=mime_type,
        )

        return await self._generate_validated_json(
            prompt,
            schema,
            image_part,
        )

    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:

        return await self._generate_validated_json(
            prompt,
            schema,
        )


def get_vision_provider(
    settings: Settings,
    override: str | None = None,
) -> BaseVisionProvider:
    """Return only Gemini; reject provider overrides that could bypass that policy."""

    selected = (
        override
        or settings.vision_provider
        or "gemini"
    ).strip().lower()

    if selected != "gemini":
        raise ValueError(
            "Google Gemini Vision is the only supported document AI provider."
        )

    return GeminiVisionProvider(settings)
