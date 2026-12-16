"""FastAPI entry point. Run from backend/: uvicorn app.main:app --reload"""

import shutil
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.create_media_dirs()
    yield


app = FastAPI(title="AI Short-Video Generator", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict[str, bool]:
    """Report whether the app is ready, without revealing any secret values."""
    return {
        "gemini_key_configured": bool(settings.gemini_api_key),
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
    }
