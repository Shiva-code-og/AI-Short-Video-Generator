"""Data shapes shared across the pipeline."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
SceneText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class VisualMode(StrEnum):
    VIDEO_BEST = "video_best"  # a picture first, then Wan 2.2 brings it to life
    VIDEO = "video"  # short clips straight from text, faster
    IMAGES = "images"  # still pictures with a slow zoom

    @property
    def is_video(self) -> bool:
        return self is not VisualMode.IMAGES


class Shape(StrEnum):
    LANDSCAPE = "landscape"  # 16:9, for YouTube and the web
    PORTRAIT = "portrait"  # 9:16, for Reels, Shorts and TikTok

    @property
    def video_size(self) -> tuple[int, int]:
        return (1280, 720) if self is Shape.LANDSCAPE else (720, 1280)

    @property
    def clip_size(self) -> tuple[int, int]:
        # The video model needs sides that are multiples of 32.
        return (1024, 576) if self is Shape.LANDSCAPE else (576, 1024)

    @property
    def caption_characters(self) -> int:
        return 38 if self is Shape.LANDSCAPE else 20


class MusicStyle(StrEnum):
    NONE = "none"
    EPIC = "epic"
    CALM = "calm"
    UPBEAT = "upbeat"


VideoTitle = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]


class StoryboardRequest(BaseModel):
    topic: Topic
    scene_count: int = Field(ge=3, le=5)


class GeneratedScene(BaseModel):
    """A scene exactly as Gemini writes it."""

    scene_number: int
    narration: SceneText
    visual_prompt: SceneText


class Scene(GeneratedScene):
    # The image model's starting number. A new seed gives a new picture for the same prompt.
    image_seed: int
    # A clip the user uploaded for this scene, such as one made in Google Flow. It is used
    # instead of a generated clip or picture.
    uploaded_clip: str | None = None


class Voice(BaseModel):
    id: str
    label: str


class Stage(StrEnum):
    SCRIPT = "script"
    ASSETS = "assets"
    REVIEW = "review"
    RENDER = "render"


class SceneEdit(BaseModel):
    narration: SceneText | None = None
    visual_prompt: SceneText | None = None
    image_seed: int | None = Field(default=None, ge=0)


class PictureOption(BaseModel):
    seed: int
    url: str


class SceneView(Scene):
    """A scene as shown to the user. A URL is empty until its file is ready."""

    audio_url: str | None
    image_url: str | None
    # Every picture made so far for this visual prompt, so the user can pick the best one.
    picture_options: list[PictureOption]


class ProjectView(BaseModel):
    id: str
    topic: str
    voice_id: str
    visual_mode: VisualMode
    shape: Shape
    music: MusicStyle
    title: str
    scene_count: int
    stage: Stage
    busy: bool
    error: str | None
    render_percent: int
    scenes: list[SceneView]
    video_url: str | None
