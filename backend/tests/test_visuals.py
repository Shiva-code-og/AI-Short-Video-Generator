import asyncio
import io
from types import SimpleNamespace

import pytest
import requests
from PIL import Image

from app.services import visuals
from app.services.visuals import VisualError


def create_image(prompt, destination):
    asyncio.run(visuals.create_image(prompt, 1, destination))


def jpeg_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (64, 36), "navy").save(buffer, format="JPEG")
    return buffer.getvalue()


def response(status=200, content=b"", retry_after=None):
    headers = {"Retry-After": retry_after} if retry_after else {}
    return SimpleNamespace(
        ok=status < 400, status_code=status, content=content, headers=headers
    )


@pytest.fixture
def service(monkeypatch):
    """A fake Pollinations with a fake clock, so waiting takes no real time."""
    state = SimpleNamespace(outcomes=[], waits=[], urls=[], now=0.0)

    def get(url, params, timeout):
        state.urls.append(url)
        outcome = state.outcomes.pop(0) if len(state.outcomes) > 1 else state.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def sleep(seconds):
        state.waits.append(seconds)
        state.now += seconds

    monkeypatch.setattr(visuals.requests, "get", get)
    monkeypatch.setattr(visuals.asyncio, "sleep", sleep)
    monkeypatch.setattr(visuals, "time", SimpleNamespace(monotonic=lambda: state.now))
    return state


def test_saves_a_valid_image(service, tmp_path):
    service.outcomes = [response(content=jpeg_bytes())]
    create_image("a cat / a dog?", tmp_path / "scene.jpg")
    assert Image.open(tmp_path / "scene.jpg").size == (64, 36)
    assert service.urls[0].endswith("a%20cat%20%2F%20a%20dog%3F")


def test_waits_as_long_as_the_service_asks(service, tmp_path):
    service.outcomes = [response(402, retry_after="42"), response(content=jpeg_bytes())]
    create_image("a cat", tmp_path / "scene.jpg")
    assert service.waits == [43]


@pytest.mark.parametrize(
    "failure",
    [
        response(503),
        response(429),
        requests.ConnectTimeout(),
        response(content=b"not an image"),
        response(content=jpeg_bytes()[:300]),
    ],
)
def test_retries_after_a_temporary_failure(service, tmp_path, failure):
    service.outcomes = [failure, response(content=jpeg_bytes())]
    create_image("a cat", tmp_path / "scene.jpg")
    assert (tmp_path / "scene.jpg").exists()


def test_gives_up_when_the_service_stays_busy(service, tmp_path):
    service.outcomes = [response(503)]
    with pytest.raises(VisualError, match="too busy"):
        create_image("a cat", tmp_path / "scene.jpg")
    assert service.now <= visuals.MAX_SECONDS_PER_IMAGE
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("status", [400, 402, 403])
def test_rejected_prompt_is_not_retried(service, tmp_path, status):
    service.outcomes = [response(status)]
    with pytest.raises(VisualError, match="rewording"):
        create_image("a cat", tmp_path / "scene.jpg")
    assert service.waits == []
