"""FastAPI entry point. Run from backend/: uvicorn app.main:app --reload"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import router
from app.config import settings

settings.create_media_dirs()

app = FastAPI(title="AI Short-Video Generator")
app.include_router(router)
if settings.cors_origins:
    # Lets the website send large uploads straight to this server instead of through its proxy.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
