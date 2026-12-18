import asyncio
from dataclasses import replace

import pytest

from app.models import Scene
from app.services import assets
from app.services.assets import AssetError, generate_assets
from app.models import Shape, VisualMode
from app.services.clips import ClipError
from app.services.visuals import VisualError
from app.services.voiceover import VOICES, VoiceoverError

VOICE = VOICES[0].id
SCENES = [
    Scene(scene_number=n, narration=f"Line {n}", visual_prompt=f"Picture {n}", image_seed=n)
    for n in (1, 2, 3)
]


@pytest.fixture
def made(monkeypatch, tmp_path):
    """Replace both services with fakes that record what they were asked to make."""
    made = []

    async def voiceover(narration, voice_id, destination, captions):
        made.append(narration)
        destination.write_bytes(b"audio")

    async def image(prompt, seed, destination, **options):
        made.append(prompt)
        destination.write_bytes(b"image")

    monkeypatch.setattr(assets, "settings", replace(assets.settings, media_dir=tmp_path))
    monkeypatch.setattr(assets, "create_voiceover", voiceover)
    monkeypatch.setattr(assets, "create_image", image)
    return made


def run(scenes=SCENES):
    return asyncio.run(generate_assets("project", list(scenes), VOICE))


def test_every_scene_gets_audio_and_an_image(made):
    result = run()
    assert [r.scene_number for r in result] == [1, 2, 3]
    assert all(r.complete for r in result)
    assert len(made) == 6


def test_only_the_edited_part_is_made_again(made):
    run()
    made.clear()
    run([SCENES[0], SCENES[1].model_copy(update={"narration": "New line"}), SCENES[2]])
    assert made == ["New line"]


def test_edits_made_while_running_are_included(made, monkeypatch):
    scenes = list(SCENES)
    working_image = assets.create_image

    async def user_edits_meanwhile(prompt, seed, destination, **options):
        if prompt == "Picture 1":
            scenes[0] = scenes[0].model_copy(update={"narration": "Late line"})
            scenes[2] = scenes[2].model_copy(update={"visual_prompt": "Late picture"})
        await working_image(prompt, seed, destination, **options)

    monkeypatch.setattr(assets, "create_image", user_edits_meanwhile)
    result = asyncio.run(generate_assets("project", scenes, VOICE))
    assert all(r.complete for r in result)
    assert "Late line" in made and "Late picture" in made
    assert "Picture 3" not in made


def test_trying_again_continues_after_a_failure(made, monkeypatch):
    working_image = assets.create_image

    async def fails_on_second(prompt, seed, destination, **options):
        if prompt == "Picture 2":
            raise VisualError("busy")
        await working_image(prompt, seed, destination, **options)

    monkeypatch.setattr(assets, "create_image", fails_on_second)
    with pytest.raises(AssetError, match="Scene 2: busy"):
        run()

    made.clear()
    monkeypatch.setattr(assets, "create_image", working_image)
    run()
    assert made == ["Picture 2", "Picture 3"]


def test_voiceover_failure_names_the_scene(made, monkeypatch):
    async def fails(*args, **options):
        raise VoiceoverError("no reply")

    monkeypatch.setattr(assets, "create_voiceover", fails)
    with pytest.raises(AssetError, match="Scene 1: no reply"):
        run()


def test_a_new_seed_makes_a_new_picture_and_keeps_the_old_one(made):
    first = run()[0].image
    made.clear()
    second = run([SCENES[0].model_copy(update={"image_seed": 99}), *SCENES[1:]])[0].image
    assert made == ["Picture 1"]
    assert first != second and first.exists() and second.exists()


@pytest.fixture
def clips(made, monkeypatch):
    """A fake clip service that records the prompt and requested length."""
    requested = []

    async def clip(prompt, seed, seconds, destination, **options):
        requested.append((prompt, seconds))
        destination.write_bytes(b"clip")

    monkeypatch.setattr(assets, "create_clip", clip)
    monkeypatch.setattr(assets, "_seconds_of_audio", lambda path: 6.25)
    return requested


def test_video_mode_makes_voices_first_then_clips_of_that_length(made, clips):
    result = asyncio.run(generate_assets("project", list(SCENES), VOICE, VisualMode.VIDEO))
    assert all(r.image.suffix == ".mp4" and r.complete for r in result)
    assert clips == [(f"Picture {n}", 6.25) for n in (1, 2, 3)]
    assert made == ["Line 1", "Line 2", "Line 3"]


def test_video_mode_uses_a_picture_when_no_clip_can_be_made(made, clips, monkeypatch):
    async def fails(prompt, *args, **options):
        if prompt == "Picture 2":
            raise ClipError("daily limit is used up")
        await clips_service(prompt, *args, **options)

    clips_service = assets.create_clip
    monkeypatch.setattr(assets, "create_clip", fails)
    result = asyncio.run(generate_assets("project", list(SCENES), VOICE, VisualMode.VIDEO))
    assert [r.image.suffix for r in result] == [".mp4", ".jpg", ".mp4"]
    assert all(r.complete for r in result)
    assert "Picture 2" in made


def test_video_mode_reports_the_scene_when_both_fail(made, clips, monkeypatch):
    async def clip_fails(*args, **options):
        raise ClipError("daily limit is used up")

    async def picture_fails(*args, **options):
        raise VisualError("too busy")

    monkeypatch.setattr(assets, "create_clip", clip_fails)
    monkeypatch.setattr(assets, "create_image", picture_fails)
    with pytest.raises(AssetError, match="Scene 1: daily limit"):
        asyncio.run(generate_assets("project", list(SCENES), VOICE, VisualMode.VIDEO))


def test_video_mode_handles_narration_edited_while_clips_are_made(made, clips, monkeypatch):
    scenes = list(SCENES)
    fake_clip = assets.create_clip

    async def user_edits_meanwhile(prompt, seed, seconds, destination, **options):
        if prompt == "Picture 1":
            scenes[1] = scenes[1].model_copy(update={"narration": "Late line"})
        await fake_clip(prompt, seed, seconds, destination, **options)

    monkeypatch.setattr(assets, "create_clip", user_edits_meanwhile)
    result = asyncio.run(generate_assets("project", scenes, VOICE, VisualMode.VIDEO))
    assert all(r.complete for r in result)
    assert "Late line" in made


def test_each_shape_gets_its_own_files_at_its_own_size(made, clips, monkeypatch):
    sizes = []
    fake_clip = assets.create_clip

    async def record(prompt, seed, seconds, destination, **options):
        sizes.append(options["size"])
        await fake_clip(prompt, seed, seconds, destination, **options)

    monkeypatch.setattr(assets, "create_clip", record)
    wide = asyncio.run(generate_assets("project", list(SCENES), VOICE, VisualMode.VIDEO))
    tall = asyncio.run(
        generate_assets("project", list(SCENES), VOICE, VisualMode.VIDEO, Shape.PORTRAIT)
    )
    assert wide[0].image != tall[0].image
    assert sizes == [(1024, 576)] * 3 + [(576, 1024)] * 3


def test_best_mode_animates_a_start_picture_and_falls_back_to_it(made, clips, monkeypatch):
    starts = []
    fake_clip = assets.create_clip

    async def record(prompt, seed, seconds, destination, **options):
        starts.append(options["start_image"])
        if prompt == "Picture 2":
            raise ClipError("daily limit is used up")
        await fake_clip(prompt, seed, seconds, destination, **options)

    monkeypatch.setattr(assets, "create_clip", record)
    result = asyncio.run(
        generate_assets("project", list(SCENES), VOICE, VisualMode.VIDEO_BEST)
    )
    assert all(start is not None and start.name.endswith("_start.jpg") for start in starts)
    assert [r.image.suffix for r in result] == [".mp4", ".jpg", ".mp4"]
    # The failed scene reuses its start picture instead of asking for another one.
    assert made.count("Picture 2") == 1
    assert result[1].image.read_bytes() == b"image"
