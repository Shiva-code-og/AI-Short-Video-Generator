import asyncio

import httpx
import pytest
from gradio_client.exceptions import AppError
from PIL import Image

from app.services import clips
from app.services.clips import LTX_SECONDS, WAN_SECONDS, ClipError, create_clip


@pytest.fixture
def models(monkeypatch, tmp_path):
    """Fake Wan and LTX models: each gives its outcomes in turn and records its calls."""
    made = tmp_path / "generated.mp4"
    made.write_bytes(b"video")
    outcomes = {"wan": [], "ltx": []}
    calls = []

    def fake(name):
        def generate(prompt, seed, seconds, extra):
            calls.append((name, seconds))
            outcome = outcomes[name].pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return str(made)

        return generate

    monkeypatch.setattr(clips, "_wan", fake("wan"))
    monkeypatch.setattr(clips, "_ltx", fake("ltx"))
    return outcomes, calls


@pytest.fixture
def start(tmp_path):
    path = tmp_path / "start.jpg"
    Image.new("RGB", (64, 36), "navy").save(path)
    return path


def run(destination, seconds=5.0, start_image=None):
    asyncio.run(create_clip("A rocket launch", 7, seconds, destination, start_image=start_image))


def test_text_only_uses_ltx(models, tmp_path):
    outcomes, calls = models
    outcomes["ltx"].append("ok")
    run(tmp_path / "scene.mp4")
    assert (tmp_path / "scene.mp4").read_bytes() == b"video"
    assert calls == [("ltx", 5.0)]


def test_with_a_start_picture_wan_goes_first(models, tmp_path, start):
    outcomes, calls = models
    outcomes["wan"].append("ok")
    run(tmp_path / "scene.mp4", seconds=6.5, start_image=start)
    assert calls == [("wan", WAN_SECONDS[1])]


def test_ltx_is_the_backup_when_wan_keeps_failing(models, tmp_path, start):
    outcomes, calls = models
    outcomes["wan"].extend([AppError("Server error"), httpx.ConnectError("down")])
    outcomes["ltx"].append("ok")
    run(tmp_path / "scene.mp4", start_image=start)
    assert [name for name, _ in calls] == ["wan", "wan", "ltx"]
    assert (tmp_path / "scene.mp4").exists()


def test_length_is_kept_within_what_each_model_allows(models, tmp_path):
    outcomes, calls = models
    outcomes["ltx"].extend(["ok", "ok"])
    run(tmp_path / "long.mp4", seconds=12)
    run(tmp_path / "short.mp4", seconds=0.5)
    assert calls == [("ltx", LTX_SECONDS[1]), ("ltx", LTX_SECONDS[0])]


def test_used_up_allowance_stops_at_once(models, tmp_path, start):
    outcomes, calls = models
    outcomes["wan"].append(AppError("You have exceeded your free GPU quota (60s requested)."))
    with pytest.raises(ClipError, match="daily limit"):
        run(tmp_path / "scene.mp4", start_image=start)
    assert calls == [("wan", 5.0)]  # LTX shares the allowance, so it is not tried
    assert not (tmp_path / "scene.mp4").exists()


def test_everything_down_gives_a_clear_message(models, tmp_path):
    outcomes, calls = models
    outcomes["ltx"].extend([AppError("Server error"), httpx.ConnectError("down")])
    with pytest.raises(ClipError, match="did not respond"):
        run(tmp_path / "scene.mp4")
    assert list(tmp_path.glob("scene*")) == []


def test_the_credit_strip_is_cut_from_the_start_picture(monkeypatch, tmp_path, start):
    sizes = []

    class FakeClient:
        def predict(self, input_image, **options):
            with Image.open(input_image["path"]) as image:
                sizes.append(image.size)
            return "clip.mp4", 1

    monkeypatch.setattr(clips, "_client", lambda space: FakeClient())
    assert clips._wan("A rocket", 7, 4.0, start) == "clip.mp4"
    assert sizes == [(64, round(36 * (1 - clips.CREDIT_STRIP)))]
