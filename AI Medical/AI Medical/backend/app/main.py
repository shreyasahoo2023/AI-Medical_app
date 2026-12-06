"""FastAPI entrypoint wiring CORS, rate limiting, security headers, and API routers."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes_analyze import router as analyze_router
from app.api.routes_documents import router as documents_router
from app.api.routes_health import router as health_router
from app.api.routes_insights import router as insights_router
from app.api.routes_reminders import router as reminders_router
from app.api.routes_voice import router as voice_router
from app.core.config import get_settings
from app.core.security import limiter
from app.services.reminder_service import reminder_scheduler

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler_task = asyncio.create_task(reminder_scheduler(settings))
    try:
        yield
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Gemini Vision AI medical document understanding and user-confirmed reminder system."
    ),
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

is_dev = settings.environment == "development"
dev_origin_regex = (
    r"^https?://(localhost|127\.0\.0\.1|\[::1\]|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?$"
    if is_dev
    else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=dev_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"] if is_dev else ["Authorization", "Content-Type", "Accept", "X-Guest-Session"],
    allow_private_network=is_dev,
)

app.include_router(health_router)
app.include_router(documents_router)
app.include_router(analyze_router)
app.include_router(insights_router)
app.include_router(voice_router)
app.include_router(reminders_router)
