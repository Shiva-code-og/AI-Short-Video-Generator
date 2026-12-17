"""Turns narration into MP3 files and timed captions using edge-tts."""

import asyncio
from pathlib import Path

import aiohttp
import edge_tts
from edge_tts.exceptions import EdgeTTSException

from app.models import Voice
from app.services.captions import SpokenWord, plan_captions, save_captions

TIMEOUT_SECONDS = 60
TICKS_PER_SECOND = 10_000_000  # edge-tts measures time in units of 100 nanoseconds

VOICES = (
    Voice(id="en-US-AndrewNeural", label="Andrew: warm, confident (US)"),
    Voice(id="en-US-AvaNeural", label="Ava: expressive, friendly (US)"),
    Voice(id="en-US-ChristopherNeural", label="Christopher: deep, authoritative (US)"),
    Voice(id="en-US-EmmaNeural", label="Emma: cheerful, clear (US)"),
    Voice(id="en-IN-PrabhatNeural", label="Prabhat: friendly (India)"),
    Voice(id="en-IN-NeerjaExpressiveNeural", label="Neerja: expressive (India)"),
)


class VoiceoverError(Exception):
    """A voiceover could not be made. The message is safe to show to the user."""


async def create_voiceover(narration: str, voice_id: str, audio: Path, captions: Path) -> None:
    if voice_id not in {voice.id for voice in VOICES}:
        raise VoiceoverError("Please choose one of the listed narrator voices.")

    # Save under a temporary name so a half-finished file is never used.
    partial = audio.with_suffix(".part")
    try:
        words = await asyncio.wait_for(_speak(narration, voice_id, partial), TIMEOUT_SECONDS)
        save_captions(plan_captions(narration, words), captions)
        partial.replace(audio)
    except (EdgeTTSException, aiohttp.ClientError, asyncio.TimeoutError) as error:
        raise VoiceoverError("The voiceover service did not respond. Please try again.") from error
    finally:
        partial.unlink(missing_ok=True)


async def _speak(narration: str, voice_id: str, destination: Path) -> list[SpokenWord]:
    """Save the speech and return when each word is spoken."""
    words = []
    speech = edge_tts.Communicate(narration, voice_id, boundary="WordBoundary")
    with destination.open("wb") as file:
        async for chunk in speech.stream():
            if chunk["type"] == "audio":
                file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append(SpokenWord(chunk["text"], chunk["offset"] / TICKS_PER_SECOND))
    return words
