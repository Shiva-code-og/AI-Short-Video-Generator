"""Runs the pipeline for each project in the background and tracks its progress.

Projects are kept in memory, so they are forgotten when the server restarts.
"""

import asyncio
import logging
import random
import uuid
from collections.abc import Coroutine
from dataclasses import dataclass, field
from pathlib import Path

from app.config import settings
from app.models import (
    MusicStyle,
    Scene,
    SceneEdit,
    Shape,
    Stage,
    StoryboardRequest,
    VisualMode,
)
from app.services.assets import (
    AssetError,
    SceneAssets,
    generate_assets,
    image_path,
    plan_assets,
    short_hash,
)
from app.services.compiler import VideoError, compile_video
from app.services.storyboard import StoryboardError, generate_storyboard

logger = logging.getLogger(__name__)

MUSIC_DIR = Path(__file__).resolve().parent.parent / "music"


class ProjectBusyError(Exception):
    """The project cannot do this right now. The message is safe to show to the user."""


@dataclass
class Project:
    request: StoryboardRequest
    voice_id: str
    visual_mode: VisualMode = VisualMode.VIDEO
    shape: Shape = Shape.LANDSCAPE
    music: MusicStyle = MusicStyle.NONE
    title: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    stage: Stage = Stage.SCRIPT
    error: str | None = None
    render_percent: int = 0
    scenes: list[Scene] = field(default_factory=list)
    # Every seed tried for each scene, in order, so earlier pictures can be chosen again.
    seeds_tried: dict[int, list[int]] = field(default_factory=dict)
    task: asyncio.Task | None = None

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def assets(self) -> list[SceneAssets]:
        return [
            plan_assets(self.id, scene, self.voice_id, self.visual_mode, self.shape)
            for scene in self.scenes
        ]

    def picture_options(self, scene: Scene) -> list[tuple[int, Path]]:
        """Pictures already made for the scene's current visual prompt."""
        seeds = self.seeds_tried.get(scene.scene_number, [scene.image_seed])
        paths = [
            (seed, image_path(self.id, scene, seed, self.visual_mode, self.shape)) for seed in seeds
        ]
        return [(seed, path) for seed, path in paths if path.exists()]

    def video_path(self) -> Path:
        """Named after the files it is made from, so an edited project needs a new video."""
        names = [name for files in self.assets() for name in (files.audio.name, files.image.name)]
        names += [self.music, self.title, self.shape]
        return settings.output_dir / self.id / f"video_{short_hash(*names)}.mp4"

    def music_file(self) -> Path | None:
        path = MUSIC_DIR / f"{self.music}.mp3"
        return path if self.music is not MusicStyle.NONE and path.exists() else None


_projects: dict[str, Project] = {}


def find_project(project_id: str) -> Project | None:
    return _projects.get(project_id)


def start_project(
    request: StoryboardRequest,
    voice_id: str,
    visual_mode: VisualMode = VisualMode.VIDEO,
    music: MusicStyle = MusicStyle.NONE,
    title: str = "",
    shape: Shape = Shape.LANDSCAPE,
) -> Project:
    project = Project(
        request=request,
        voice_id=voice_id,
        visual_mode=visual_mode,
        music=music,
        title=title,
        shape=shape,
    )
    _projects[project.id] = project
    _start(project, _write_script_and_assets(project))
    return project


def start_assets(project: Project) -> None:
    """Create files for edited scenes, or continue after an error."""
    _check_can_start(project)
    _start_assets(project)


def start_render(project: Project) -> None:
    _check_can_start(project)
    _start(project, _create_assets_and_render(project))


def edit_scene(project: Project, scene_number: int, edit: SceneEdit) -> None:
    _check_not_rendering(project)
    index = scene_number - 1
    project.scenes[index] = project.scenes[index].model_copy(
        update=edit.model_dump(exclude_none=True)
    )
    _remember_seed(project, project.scenes[index])


def use_uploaded_clip(project: Project, scene_number: int, file_name: str | None) -> None:
    """Use an uploaded clip for the scene, or go back to the generated one with None."""
    _check_not_rendering(project)
    index = scene_number - 1
    project.scenes[index] = project.scenes[index].model_copy(
        update={"uploaded_clip": file_name}
    )


def new_picture(project: Project, scene_number: int) -> None:
    """Make another picture from the same visual prompt, keeping the earlier ones."""
    _check_not_rendering(project)
    index = scene_number - 1
    seed = random.randrange(1_000, 1_000_000)
    project.scenes[index] = project.scenes[index].model_copy(update={"image_seed": seed})
    _remember_seed(project, project.scenes[index])
    # If files are already being made, the running job picks up the change by itself.
    if not project.busy:
        _start_assets(project)


def _remember_seed(project: Project, scene: Scene) -> None:
    seeds = project.seeds_tried.setdefault(scene.scene_number, [scene.scene_number])
    if scene.image_seed not in seeds:
        seeds.append(scene.image_seed)


def _check_not_rendering(project: Project) -> None:
    if project.busy and project.stage is Stage.RENDER:
        raise ProjectBusyError("The video is rendering. Wait for it to finish before editing.")


def _check_can_start(project: Project) -> None:
    if project.busy:
        raise ProjectBusyError("This project is still working. Wait for it to finish.")
    if not project.scenes:
        raise ProjectBusyError("This project has no storyboard. Start a new one.")


def _start_assets(project: Project) -> None:
    # Set the stage now, so the reply to this request already shows the work as started.
    project.stage = Stage.ASSETS
    _start(project, _create_assets(project))


def _start(project: Project, steps: Coroutine) -> None:
    project.error = None
    project.task = asyncio.create_task(_run(project, steps))


async def _run(project: Project, steps: Coroutine) -> None:
    """Run the steps. On failure, the stage stays where it was so the user sees what failed."""
    try:
        await steps
    except (StoryboardError, AssetError, VideoError) as error:
        project.error = str(error)
    except Exception:
        logger.exception("Project %s failed unexpectedly", project.id)
        project.error = "Something went wrong. Please try again."


async def _write_script_and_assets(project: Project) -> None:
    project.stage = Stage.SCRIPT
    project.scenes = await asyncio.to_thread(generate_storyboard, project.request)
    await _create_assets(project)


async def _create_assets(project: Project) -> None:
    project.stage = Stage.ASSETS
    await generate_assets(
        project.id, project.scenes, project.voice_id, project.visual_mode, project.shape
    )
    project.stage = Stage.REVIEW


async def _create_assets_and_render(project: Project) -> None:
    await _create_assets(project)
    project.stage = Stage.RENDER
    project.render_percent = 0

    def report(percent: int) -> None:
        project.render_percent = percent

    video = project.video_path()
    if not video.exists():
        await asyncio.to_thread(
            compile_video,
            project.assets(),
            video,
            report,
            project.music_file(),
            project.title,
            project.shape.video_size,
        )
    project.stage = Stage.REVIEW
