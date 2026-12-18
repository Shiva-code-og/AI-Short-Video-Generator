"""The web API used by the React app."""

import re
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import field_validator

from app.config import settings
from app.models import (
    PictureOption,
    ProjectView,
    SceneEdit,
    SceneView,
    MusicStyle,
    Shape,
    StoryboardRequest,
    VideoTitle,
    VisualMode,
    Voice,
)
from app.services import projects
from app.services.projects import Project, ProjectBusyError
from app.services.voiceover import VOICES

router = APIRouter(prefix="/api")


class CreateProject(StoryboardRequest):
    voice_id: str
    visual_mode: VisualMode = VisualMode.VIDEO
    shape: Shape = Shape.LANDSCAPE
    music: MusicStyle = MusicStyle.EPIC
    title: VideoTitle = ""

    @field_validator("voice_id")
    @classmethod
    def voice_is_listed(cls, value: str) -> str:
        if value not in {voice.id for voice in VOICES}:
            raise ValueError("Choose one of the listed voices.")
        return value


async def get_project(project_id: str) -> Project:
    project = projects.find_project(project_id)
    if project is None:
        raise HTTPException(404, "This project was not found. Start a new one.")
    return project


def media_url(path: Path) -> str | None:
    if not path.exists():
        return None
    return f"/media/{path.relative_to(settings.media_dir).as_posix()}"


def to_view(project: Project) -> ProjectView:
    return ProjectView(
        id=project.id,
        topic=project.request.topic,
        voice_id=project.voice_id,
        visual_mode=project.visual_mode,
        shape=project.shape,
        music=project.music,
        title=project.title,
        scene_count=project.request.scene_count,
        stage=project.stage,
        busy=project.busy,
        error=project.error,
        render_percent=project.render_percent,
        scenes=[
            SceneView(
                **scene.model_dump(),
                audio_url=media_url(files.audio),
                image_url=media_url(files.image),
                picture_options=[
                    PictureOption(seed=seed, url=media_url(path))
                    for seed, path in project.picture_options(scene)
                ],
            )
            for scene, files in zip(project.scenes, project.assets())
        ],
        video_url=media_url(project.video_path()),
    )


@router.get("/health")
def health() -> dict[str, bool]:
    """Report whether the app is ready, without revealing any secret values."""
    return {
        "gemini_key_configured": bool(settings.gemini_api_key),
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
    }


@router.get("/voices")
def list_voices() -> list[Voice]:
    return list(VOICES)


# The project routes are async so that they all run on the event loop, one at a time.
# That keeps project changes safe without locks.


@router.post("/projects", status_code=202)
async def create_project(request: CreateProject) -> ProjectView:
    """Start writing the script and creating the assets in the background."""
    project = projects.start_project(
        request,
        request.voice_id,
        request.visual_mode,
        request.music,
        request.title,
        request.shape,
    )
    return to_view(project)


@router.get("/projects/{project_id}")
async def read_project(project: Project = Depends(get_project)) -> ProjectView:
    return to_view(project)


@router.patch("/projects/{project_id}/scenes/{scene_number}")
async def edit_scene(
    scene_number: int, edit: SceneEdit, project: Project = Depends(get_project)
) -> ProjectView:
    if not 1 <= scene_number <= len(project.scenes):
        raise HTTPException(404, "This scene was not found.")
    try:
        projects.edit_scene(project, scene_number, edit)
    except ProjectBusyError as error:
        raise HTTPException(409, str(error)) from error
    return to_view(project)


@router.post("/projects/{project_id}/scenes/{scene_number}/new-picture", status_code=202)
async def new_picture(scene_number: int, project: Project = Depends(get_project)) -> ProjectView:
    """Make another picture for the scene. Earlier pictures stay available to choose."""
    if not 1 <= scene_number <= len(project.scenes):
        raise HTTPException(404, "This scene was not found.")
    try:
        projects.new_picture(project, scene_number)
    except ProjectBusyError as error:
        raise HTTPException(409, str(error)) from error
    return to_view(project)


@router.post("/projects/{project_id}/assets", status_code=202)
async def create_assets(project: Project = Depends(get_project)) -> ProjectView:
    """Create files for edited scenes, or continue after an error."""
    try:
        projects.start_assets(project)
    except ProjectBusyError as error:
        raise HTTPException(409, str(error)) from error
    return to_view(project)


@router.post("/projects/{project_id}/render", status_code=202)
async def render(project: Project = Depends(get_project)) -> ProjectView:
    try:
        projects.start_render(project)
    except ProjectBusyError as error:
        raise HTTPException(409, str(error)) from error
    return to_view(project)


@router.get("/projects/{project_id}/video")
async def download_video(project: Project = Depends(get_project)) -> FileResponse:
    video = project.video_path()
    if not video.exists():
        raise HTTPException(404, "The video is not ready yet.")
    name = re.sub(r"[^a-z0-9]+", "-", project.request.topic.lower()).strip("-")[:60]
    return FileResponse(video, media_type="video/mp4", filename=f"{name or 'video'}.mp4")
