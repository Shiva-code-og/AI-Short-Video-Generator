import asyncio

import httpx
import pytest
from gradio_client.exceptions import AppError

from app.services import clips
from app.services.clips import MAX_SECONDS, ClipError, create_clip


@pytest.fixture
def service(monkeypatch, tmp_path):
    """A fake LTX-Video demo: gives each outcome in turn and records the lengths asked for."""
    source = tmp_path / "generated.mp4"
    source.write_bytes(b"video")
    calls = []

    def generate(prompt, seed, seconds, size):
        calls.append(seconds)
        outcome = calls_outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return str(source)

    calls_outcomes = []
    monkeypatch.setattr(clips, "_generate", generate)
    return calls, calls_outcomes


def run(destination, seconds=5.0):
    asyncio.run(create_clip("A rocket launch", 7, seconds, destination))


def test_saves_the_clip(service, tmp_path):
    calls, outcomes = service
    outcomes.append("ok")
    run(tmp_path / "scene.mp4")
    assert (tmp_path / "scene.mp4").read_bytes() == b"video"
    assert calls == [5.0]


def test_length_is_kept_within_what_the_model_allows(service, tmp_path):
    calls, outcomes = service
    outcomes.extend(["ok", "ok"])
    run(tmp_path / "long.mp4", seconds=12)
    run(tmp_path / "short.mp4", seconds=0.5)
    assert calls == [MAX_SECONDS, 2.0]


def test_a_failed_attempt_is_tried_again(service, tmp_path):
    calls, outcomes = service
    outcomes.extend([httpx.ReadTimeout("slow"), "ok"])
    run(tmp_path / "scene.mp4")
    assert len(calls) == 2 and (tmp_path / "scene.mp4").exists()


def test_used_up_allowance_gives_a_clear_message_at_once(service, tmp_path):
    calls, outcomes = service
    outcomes.append(AppError("You have exceeded your free GPU quota (60s requested vs. 12s left)."))
    with pytest.raises(ClipError, match="daily limit"):
        run(tmp_path / "scene.mp4")
    assert len(calls) == 1 and not (tmp_path / "scene.mp4").exists()


def test_service_down_gives_a_clear_message(service, tmp_path):
    calls, outcomes = service
    outcomes.extend([AppError("Server error"), httpx.ConnectError("down")])
    with pytest.raises(ClipError, match="did not respond"):
        run(tmp_path / "scene.mp4")
    assert list(tmp_path.glob("scene*")) == []
