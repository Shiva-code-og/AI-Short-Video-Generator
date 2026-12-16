import asyncio
from dataclasses import replace

import pytest

from app.models import Scene
from app.services import assets
from app.services.assets import AssetError, generate_assets
from app.services.visuals import VisualError
from app.services.voiceover import VOICES, VoiceoverError

VOICE = VOICES[0].id
SCENES = [
    Scene(scene_number=n, narration=f"Line {n}", visual_prompt=f"Picture {n}") for n in (1, 2, 3)
]


@pytest.fixture
def made(monkeypatch, tmp_path):
    """Replace both services with fakes that record what they were asked to make."""
    made = []

    async def voiceover(narration, voice_id, destination):
        made.append(narration)
        destination.write_bytes(b"audio")

    def image(prompt, destination):
        made.append(prompt)
        destination.write_bytes(b"image")

    monkeypatch.setattr(assets, "settings", replace(assets.settings, media_dir=tmp_path))
    monkeypatch.setattr(assets, "create_voiceover", voiceover)
    monkeypatch.setattr(assets, "create_image", image)
    return made


def run(scenes=SCENES, **kwargs):
    return asyncio.run(generate_assets("project", scenes, VOICE, **kwargs))


def test_every_scene_gets_audio_and_an_image(made):
    ready = []
    result = run(on_ready=ready.append)
    assert [r.scene_number for r in result] == [1, 2, 3]
    assert all(r.audio.exists() and r.image.exists() for r in result)
    assert len(ready) == 6


def test_only_the_edited_part_is_made_again(made):
    run()
    made.clear()
    edited = [SCENES[0], SCENES[1].model_copy(update={"narration": "New line"}), SCENES[2]]
    run(edited)
    assert made == ["New line"]


def test_trying_again_continues_after_a_failure(made, monkeypatch):
    working_image = assets.create_image

    def fails_on_second(prompt, destination):
        if prompt == "Picture 2":
            raise VisualError("busy")
        working_image(prompt, destination)

    monkeypatch.setattr(assets, "create_image", fails_on_second)
    with pytest.raises(AssetError, match="Scene 2: busy"):
        run()

    made.clear()
    monkeypatch.setattr(assets, "create_image", working_image)
    run()
    assert made == ["Picture 2", "Picture 3"]


def test_voiceover_failure_names_the_scene(made, monkeypatch):
    async def fails(*args):
        raise VoiceoverError("no reply")

    monkeypatch.setattr(assets, "create_voiceover", fails)
    with pytest.raises(AssetError, match="Scene 1: no reply"):
        run()
