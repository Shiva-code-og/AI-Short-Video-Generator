"""Application settings, read once from backend/.env."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODELS = "gemini-2.5-flash,gemini-3.6-flash,gemini-3.5-flash-lite"


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_models: tuple[str, ...]
    media_dir: Path
    hf_token: str
    cors_origins: tuple[str, ...]

    @property
    def audio_dir(self) -> Path:
        return self.media_dir / "audio"

    @property
    def visuals_dir(self) -> Path:
        return self.media_dir / "visuals"

    @property
    def output_dir(self) -> Path:
        return self.media_dir / "output"

    def create_media_dirs(self) -> None:
        for folder in (self.audio_dir, self.visuals_dir, self.output_dir):
            folder.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    load_dotenv(BACKEND_DIR / ".env")
    models = os.getenv("GEMINI_MODELS") or DEFAULT_MODELS
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_models=tuple(m.strip() for m in models.split(",") if m.strip()),
        media_dir=Path(os.getenv("MEDIA_DIR") or BACKEND_DIR / "media"),
        hf_token=os.getenv("HF_TOKEN", "").strip(),
        cors_origins=tuple(
            origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()
        ),
    )


settings = load_settings()
