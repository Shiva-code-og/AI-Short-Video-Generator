"""Data shapes shared across the pipeline."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
SceneText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class StoryboardRequest(BaseModel):
    topic: Topic
    scene_count: int = Field(ge=3, le=5)


class Scene(BaseModel):
    scene_number: int
    narration: SceneText
    visual_prompt: SceneText
