import json
from dataclasses import replace
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors
from pydantic import ValidationError

from app.models import StoryboardRequest
from app.services import storyboard
from app.services.storyboard import StoryboardError, build_prompt, generate_storyboard

REQUEST = StoryboardRequest(topic="Why cats purr", scene_count=3)


def reply(
    count=3, narration="word " * 18, first_number=1, visual="A cat, view {}"
):
    return json.dumps(
        [
            {"scene_number": first_number + i, "narration": narration, "visual_prompt": visual.format(i)}
            for i in range(count)
        ]
    )


def api_error(code):
    return errors.APIError(code, {"error": {"message": "failed", "status": "FAILED"}})


class FakeClient:
    """Stands in for Gemini: gives each outcome in turn and records the models asked."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.models_asked = []
        self.models = self

    def generate_content(self, model, contents, config):
        self.models_asked.append(model)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


@pytest.fixture(autouse=True)
def two_models(monkeypatch):
    fake = replace(storyboard.settings, gemini_models=("first", "backup"))
    monkeypatch.setattr(storyboard, "settings", fake)


def test_returns_scenes_from_the_first_model():
    client = FakeClient(reply())
    scenes = generate_storyboard(REQUEST, client)
    assert [s.scene_number for s in scenes] == [1, 2, 3]
    assert [s.image_seed for s in scenes] == [1, 2, 3]
    assert client.models_asked == ["first"]


def test_scene_numbers_are_made_sequential():
    scenes = generate_storyboard(REQUEST, FakeClient(reply(first_number=0)))
    assert [s.scene_number for s in scenes] == [1, 2, 3]


@pytest.mark.parametrize(
    "failure",
    [api_error(503), api_error(429), api_error(404), httpx2.ConnectTimeout("timed out")],
)
def test_backup_model_is_used_when_the_first_is_unavailable(failure):
    client = FakeClient(failure, reply())
    assert len(generate_storyboard(REQUEST, client)) == 3
    assert client.models_asked == ["first", "backup"]


@pytest.mark.parametrize(
    "bad_reply",
    [
        "not json",
        None,
        reply(count=2),
        reply(narration="   "),
        reply(narration="word " * 40),
        reply(narration="word " * 10),
        reply(visual="The same cat"),
    ],
)
def test_unusable_reply_gets_a_second_try_before_the_backup(bad_reply):
    client = FakeClient(bad_reply, reply())
    assert len(generate_storyboard(REQUEST, client)) == 3
    assert client.models_asked == ["first", "first"]

    client = FakeClient(bad_reply, bad_reply, reply())
    assert len(generate_storyboard(REQUEST, client)) == 3
    assert client.models_asked == ["first", "first", "backup"]


@pytest.mark.parametrize("code", [400, 401, 403])
def test_rejected_key_stops_at_once(code):
    client = FakeClient(api_error(code))
    with pytest.raises(StoryboardError, match="GEMINI_API_KEY"):
        generate_storyboard(REQUEST, client)
    assert client.models_asked == ["first"]


def test_all_models_busy_gives_a_clear_error():
    with pytest.raises(StoryboardError, match="busy or unreachable"):
        generate_storyboard(REQUEST, FakeClient(api_error(503), api_error(503)))


def test_unusable_replies_suggest_rewording():
    with pytest.raises(StoryboardError, match="rewording"):
        generate_storyboard(REQUEST, FakeClient(*["not json"] * 4))


def test_missing_key_gives_a_clear_error(monkeypatch):
    fake = replace(storyboard.settings, gemini_api_key="")
    monkeypatch.setattr(storyboard, "settings", fake)
    with pytest.raises(StoryboardError, match="missing"):
        generate_storyboard(REQUEST)


def test_prompt_contains_topic_count_and_word_budget():
    prompt = build_prompt(REQUEST)
    assert "Why cats purr" in prompt
    assert "exactly 3 scenes" in prompt
    assert "about 19 words" in prompt


@pytest.mark.parametrize("topic,count", [("  ", 3), ("hi", 3), ("x" * 501, 3), ("cats", 2), ("cats", 6)])
def test_bad_requests_are_rejected(topic, count):
    with pytest.raises(ValidationError):
        StoryboardRequest(topic=topic, scene_count=count)
