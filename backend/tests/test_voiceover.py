import asyncio

import aiohttp
import pytest
from edge_tts.exceptions import NoAudioReceived

from app.services import voiceover
from app.services.captions import Caption, load_captions
from app.services.voiceover import VOICES, VoiceoverError, create_voiceover


def fake_edge_tts(monkeypatch, error=None):
    class FakeCommunicate:
        def __init__(self, text, voice, boundary):
            assert boundary == "WordBoundary"

        async def stream(self):
            yield {"type": "audio", "data": b"audio"}
            if error:
                raise error
            yield {"type": "WordBoundary", "text": "Hello", "offset": 1_000_000}
            yield {"type": "WordBoundary", "text": "there", "offset": 5_000_000}

    monkeypatch.setattr(voiceover.edge_tts, "Communicate", FakeCommunicate)


def create(folder, voice_id=VOICES[0].id):
    files = (folder / "scene.mp3", folder / "scene.json")
    asyncio.run(create_voiceover("Hello there.", voice_id, *files))


def test_saves_the_mp3_and_timed_captions(monkeypatch, tmp_path):
    fake_edge_tts(monkeypatch)
    create(tmp_path)
    assert (tmp_path / "scene.mp3").read_bytes() == b"audio"
    assert load_captions(tmp_path / "scene.json") == [Caption("Hello there.", 0.1, (0.1, 0.5))]
    assert len(list(tmp_path.iterdir())) == 2


@pytest.mark.parametrize(
    "error", [NoAudioReceived("none"), aiohttp.ClientError(), asyncio.TimeoutError()]
)
def test_failure_is_clear_and_leaves_no_file(monkeypatch, tmp_path, error):
    fake_edge_tts(monkeypatch, error)
    monkeypatch.setattr(voiceover, "RETRY_DELAY_SECONDS", 0)
    with pytest.raises(VoiceoverError, match="did not respond"):
        create(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_unknown_voice_is_rejected(tmp_path):
    with pytest.raises(VoiceoverError, match="listed"):
        create(tmp_path, "made-up-voice")


def test_a_brief_failure_is_tried_again(monkeypatch, tmp_path):
    attempts = []

    class FlakyCommunicate:
        def __init__(self, text, voice, boundary):
            pass

        async def stream(self):
            attempts.append(1)
            if len(attempts) == 1:
                raise NoAudioReceived("hiccup")
            yield {"type": "audio", "data": b"audio"}
            yield {"type": "WordBoundary", "text": "Hello", "offset": 0}

    monkeypatch.setattr(voiceover.edge_tts, "Communicate", FlakyCommunicate)
    monkeypatch.setattr(voiceover, "RETRY_DELAY_SECONDS", 0)
    create(tmp_path)
    assert len(attempts) == 2
    assert (tmp_path / "scene.mp3").read_bytes() == b"audio"
