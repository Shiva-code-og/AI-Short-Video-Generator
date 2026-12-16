import asyncio

import aiohttp
import pytest
from edge_tts.exceptions import NoAudioReceived

from app.services import voiceover
from app.services.voiceover import VOICES, VoiceoverError, create_voiceover


def fake_edge_tts(monkeypatch, error=None):
    class FakeCommunicate:
        def __init__(self, text, voice):
            pass

        async def save(self, path):
            with open(path, "wb") as file:
                file.write(b"audio")
            if error:
                raise error

    monkeypatch.setattr(voiceover.edge_tts, "Communicate", FakeCommunicate)


def test_saves_the_mp3(monkeypatch, tmp_path):
    fake_edge_tts(monkeypatch)
    asyncio.run(create_voiceover("Hello", VOICES[0].id, tmp_path / "scene.mp3"))
    assert [p.name for p in tmp_path.iterdir()] == ["scene.mp3"]


@pytest.mark.parametrize(
    "error", [NoAudioReceived("none"), aiohttp.ClientError(), asyncio.TimeoutError()]
)
def test_failure_is_clear_and_leaves_no_file(monkeypatch, tmp_path, error):
    fake_edge_tts(monkeypatch, error)
    with pytest.raises(VoiceoverError, match="did not respond"):
        asyncio.run(create_voiceover("Hello", VOICES[0].id, tmp_path / "scene.mp3"))
    assert list(tmp_path.iterdir()) == []


def test_unknown_voice_is_rejected(tmp_path):
    with pytest.raises(VoiceoverError, match="listed"):
        asyncio.run(create_voiceover("Hello", "made-up-voice", tmp_path / "scene.mp3"))
