"""Creates the voiceover and image for every scene."""

import asyncio
import hashlib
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

    @property
    def captions(self) -> Path:
        return self.audio.with_suffix(".json")

    @property
    def complete(self) -> bool:
        return self.audio.exists() and self.image.exists()


def short_hash(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def image_path(project_id: str, scene: Scene, seed: int) -> Path:
    name = f"scene_{scene.scene_number}_{short_hash(scene.visual_prompt, str(seed))}.jpg"
    return settings.visuals_dir / project_id / name


def plan_assets(project_id: str, scene: Scene, voice_id: str) -> SceneAssets:
    """Decide the file names for a scene.

    Each name includes a hash of what the file was made from. An unchanged scene keeps its
    files, and an edited scene gets new names, so only edited parts are generated again.
    """
    name = f"scene_{scene.scene_number}"
    audio_hash = short_hash(voice_id, scene.narration)
    return SceneAssets(
        scene_number=scene.scene_number,
        audio=settings.audio_dir / project_id / f"{name}_{audio_hash}.mp3",
        image=image_path(project_id, scene, scene.image_seed),
    )


async def generate_assets(
    project_id: str, scenes: list[Scene], voice_id: str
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
        files = plan_assets(project_id, scene, voice_id)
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
            path = plan_assets(project_id, scene, voice_id).image
            if not path.exists():
                try:
                    await create_image(scene.visual_prompt, scene.image_seed, path)
                except VisualError as error:
                    raise AssetError(f"Scene {scene.scene_number}: {error}") from error

    while True:
        # Voiceovers run together. Images run one by one because of the free limit.
        results = await asyncio.gather(
            make_images(),
            *(make_audio(index) for index in range(len(scenes))),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException):
                raise result

        plan = [plan_assets(project_id, scene, voice_id) for scene in scenes]
        if all(files.complete for files in plan):
            return plan
