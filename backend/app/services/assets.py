"""Creates the voiceover and the picture or video clip for every scene."""

import asyncio
import hashlib
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from moviepy import AudioFileClip

from app.models import Scene, Shape, VisualMode
from app.services.clips import ClipError, create_clip
from app.services.visuals import VisualError, create_image
from app.services.voiceover import VoiceoverError, create_voiceover


logger = logging.getLogger(__name__)


class AssetError(Exception):
    """Some assets could not be made. The message is safe to show to the user."""


@dataclass(frozen=True)
class SceneAssets:
    scene_number: int
    audio: Path
    # The scene's picture (.jpg), or its video clip (.mp4) in video mode.
    image: Path

    @property
    def captions(self) -> Path:
        return self.audio.with_suffix(".json")

    @property
    def complete(self) -> bool:
        return self.audio.exists() and self.image.exists()


def short_hash(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def image_path(
    project_id: str, scene: Scene, seed: int, mode: VisualMode, shape: Shape = Shape.LANDSCAPE
) -> Path:
    suffix = ".mp4" if mode.is_video else ".jpg"
    parts = [scene.visual_prompt, str(seed)] + ([shape] if shape is Shape.PORTRAIT else [])
    if mode is VisualMode.VIDEO_BEST:
        parts.append(mode)
    name = f"scene_{scene.scene_number}_{short_hash(*parts)}{suffix}"
    return settings.visuals_dir / project_id / name


def plan_assets(
    project_id: str,
    scene: Scene,
    voice_id: str,
    mode: VisualMode = VisualMode.IMAGES,
    shape: Shape = Shape.LANDSCAPE,
) -> SceneAssets:
    """Decide the file names for a scene.

    Each name includes a hash of what the file was made from. An unchanged scene keeps its
    files, and an edited scene gets new names, so only edited parts are generated again.
    """
    name = f"scene_{scene.scene_number}"
    audio_hash = short_hash(voice_id, scene.narration)
    return SceneAssets(
        scene_number=scene.scene_number,
        audio=settings.audio_dir / project_id / f"{name}_{audio_hash}.mp3",
        image=_visual_path(project_id, scene, mode, shape),
    )


def _visual_path(project_id: str, scene: Scene, mode: VisualMode, shape: Shape) -> Path:
    """The uploaded clip if there is one. In video mode, the generated clip, or a picture
    made instead when no clip could be made."""
    if scene.uploaded_clip:
        return settings.visuals_dir / project_id / scene.uploaded_clip
    path = image_path(project_id, scene, scene.image_seed, mode, shape)
    if mode.is_video and not path.exists():
        fallback = image_path(project_id, scene, scene.image_seed, VisualMode.IMAGES, shape)
        if fallback.exists():
            return fallback
    return path


async def generate_assets(
    project_id: str,
    scenes: list[Scene],
    voice_id: str,
    mode: VisualMode = VisualMode.IMAGES,
    shape: Shape = Shape.LANDSCAPE,
) -> list[SceneAssets]:
    """Create every missing file. Raises AssetError if one cannot be made.

    The user may edit `scenes` while this runs. Each scene is read just before its file is
    made, and the work repeats until every scene's current text has its files.
    Finished files are kept after an error, so trying again continues from where it stopped.
    """
    (settings.audio_dir / project_id).mkdir(parents=True, exist_ok=True)
    (settings.visuals_dir / project_id).mkdir(parents=True, exist_ok=True)

    async def make_audio(index: int) -> None:
        scene = scenes[index]
        files = plan_assets(project_id, scene, voice_id, mode, shape)
        if not files.audio.exists():
            try:
                await create_voiceover(
                    scene.narration, voice_id, files.audio, files.captions
                )
            except VoiceoverError as error:
                raise AssetError(f"Scene {scene.scene_number}: {error}") from error

    async def make_images() -> None:
        for index in range(len(scenes)):
            scene = scenes[index]
            path = plan_assets(project_id, scene, voice_id, mode, shape).image
            if not path.exists():
                try:
                    await create_image(
                        scene.visual_prompt, scene.image_seed, path, size=shape.video_size
                    )
                except VisualError as error:
                    raise AssetError(f"Scene {scene.scene_number}: {error}") from error

    async def make_clips() -> None:
        for index in range(len(scenes)):
            scene = scenes[index]
            files = plan_assets(project_id, scene, voice_id, mode, shape)
            if not files.image.exists():
                # The narration may have been edited since the voices were made.
                await make_audio(index)
                picture = image_path(
                    project_id, scene, scene.image_seed, VisualMode.IMAGES, shape
                )
                start = await make_start_picture(scene, picture)
                try:
                    seconds = await asyncio.to_thread(_seconds_of_audio, files.audio)
                    await create_clip(
                        scene.visual_prompt,
                        scene.image_seed,
                        seconds,
                        files.image,
                        size=shape.clip_size,
                        start_image=start,
                    )
                except ClipError as clip_error:
                    # No clip today, so use a picture instead and keep the video going.
                    logger.warning("Scene %s: %s", scene.scene_number, clip_error)
                    try:
                        if start is not None:
                            shutil.copyfile(start, picture)
                        else:
                            await create_image(
                                scene.visual_prompt,
                                scene.image_seed,
                                picture,
                                size=shape.video_size,
                            )
                    except VisualError as error:
                        raise AssetError(f"Scene {scene.scene_number}: {clip_error}") from error

    async def make_start_picture(scene: Scene, picture: Path) -> Path | None:
        """In best mode, a picture for the video model to bring to life. None if it fails."""
        if mode is not VisualMode.VIDEO_BEST:
            return None
        start = picture.with_name(f"{picture.stem}_start.jpg")
        if not start.exists():
            try:
                await create_image(
                    scene.visual_prompt, scene.image_seed, start, size=shape.video_size
                )
            except VisualError as error:
                logger.warning("Scene %s: no start picture: %s", scene.scene_number, error)
                return None
        return start

    async def make_all_audio() -> None:
        results = await asyncio.gather(
            *(make_audio(index) for index in range(len(scenes))), return_exceptions=True
        )
        _raise_first_error(results)

    while True:
        if mode.is_video:
            # Each clip is made as long as its voiceover, so the voices come first.
            await make_all_audio()
            await make_clips()
        else:
            # Voiceovers run together. Images run one by one because of the free limit.
            _raise_first_error(
                await asyncio.gather(make_images(), make_all_audio(), return_exceptions=True)
            )

        plan = [plan_assets(project_id, scene, voice_id, mode, shape) for scene in scenes]
        if all(files.complete for files in plan):
            return plan


def _raise_first_error(results: list) -> None:
    for result in results:
        if isinstance(result, BaseException):
            raise result


def _seconds_of_audio(path: Path) -> float:
    with AudioFileClip(str(path)) as audio:
        return audio.duration
