"""Creates the voiceover and image for every scene."""

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.models import Scene
from app.services.visuals import VisualError, create_image
from app.services.voiceover import VoiceoverError, create_voiceover


class AssetError(Exception):
    """Some assets could not be made. The message is safe to show to the user."""


@dataclass(frozen=True)
class SceneAssets:
    scene_number: int
    audio: Path
    image: Path


def plan_assets(project_id: str, scene: Scene, voice_id: str) -> SceneAssets:
    """Decide the file names for a scene.

    Each name includes a hash of what the file was made from. An unchanged scene keeps its
    files, and an edited scene gets new names, so only edited parts are generated again.
    """
    name = f"scene_{scene.scene_number}"
    audio_hash = _short_hash(voice_id, scene.narration)
    image_hash = _short_hash(scene.visual_prompt)
    return SceneAssets(
        scene_number=scene.scene_number,
        audio=settings.audio_dir / project_id / f"{name}_{audio_hash}.mp3",
        image=settings.visuals_dir / project_id / f"{name}_{image_hash}.jpg",
    )


async def generate_assets(
    project_id: str,
    scenes: list[Scene],
    voice_id: str,
    on_ready: Callable[[Path], None] = lambda path: None,
) -> list[SceneAssets]:
    """Create any missing files. Raises AssetError unless every scene is complete.

    Finished files are kept after an error, so trying again continues from where it stopped.
    """
    plan = [plan_assets(project_id, scene, voice_id) for scene in scenes]
    (settings.audio_dir / project_id).mkdir(parents=True, exist_ok=True)
    (settings.visuals_dir / project_id).mkdir(parents=True, exist_ok=True)

    async def make_audio(scene: Scene, files: SceneAssets) -> None:
        if not files.audio.exists():
            try:
                await create_voiceover(scene.narration, voice_id, files.audio)
            except VoiceoverError as error:
                raise AssetError(f"Scene {scene.scene_number}: {error}") from error
        on_ready(files.audio)

    async def make_images() -> None:
        for scene, files in zip(scenes, plan):
            if not files.image.exists():
                try:
                    await asyncio.to_thread(create_image, scene.visual_prompt, files.image)
                except VisualError as error:
                    raise AssetError(f"Scene {scene.scene_number}: {error}") from error
            on_ready(files.image)

    # Voiceovers run together. Images run one by one because of the free limit.
    results = await asyncio.gather(
        make_images(),
        *(make_audio(scene, files) for scene, files in zip(scenes, plan)),
        return_exceptions=True,
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result
    return plan


def _short_hash(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]
