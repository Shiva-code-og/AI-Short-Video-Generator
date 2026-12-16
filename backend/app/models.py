"""Data shapes shared across the pipeline."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
SceneText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class StoryboardRequest(BaseModel):
    topic: Topic
    scene_count: int = Field(ge=3, le=5)


class Scene(BaseModel):
    scene_number: int
    narration: SceneText
    visual_prompt: SceneText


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


class SceneView(Scene):
    """A scene as shown to the user. A URL is empty until its file is ready."""

    audio_url: str | None
    image_url: str | None


class ProjectView(BaseModel):
    id: str
    topic: str
    voice_id: str
    scene_count: int
    stage: Stage
    busy: bool
    error: str | None
    render_percent: int
    scenes: list[SceneView]
    video_url: str | None
