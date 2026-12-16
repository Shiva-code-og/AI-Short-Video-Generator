"""FastAPI entry point. Run from backend/: uvicorn app.main:app --reload"""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import router
from app.config import settings

settings.create_media_dirs()

app = FastAPI(title="AI Short-Video Generator")
app.include_router(router)
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
