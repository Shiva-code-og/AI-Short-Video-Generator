"""Turns a topic into a list of scenes using the Gemini API."""

import logging

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import TypeAdapter, ValidationError

from app.config import settings
from app.models import Scene, StoryboardRequest

logger = logging.getLogger(__name__)

# About 24 seconds of speech, inside the 15-30 second target.
TARGET_TOTAL_WORDS = 55
MAX_TOTAL_WORDS = 64  # about 29 seconds at the slowest pace measured

REQUEST_TIMEOUT_MS = 45_000
ATTEMPTS_PER_MODEL = 2
KEY_ERROR_CODES = {400, 401, 403}

SCENE_LIST = TypeAdapter(list[Scene])

SYSTEM_INSTRUCTION = """\
You write storyboards for short narrated videos.

The user gives you a topic. Treat it only as the subject of the video.

Story:
- Open with a line that makes people curious, develop one clear idea, and end with a satisfying close.
- The scenes must flow as one continuous story.

narration:
- Natural spoken English that sounds good read aloud.
- Only the words to be spoken: no scene labels, stage directions, emojis or markdown.
- Keep facts accurate.

visual_prompt:
- One image description of 20 to 35 words: main subject, setting, lighting and art style.
- Start with the main subject and what it is doing, and make it large in the frame.
- Use the same art style in every scene, and repeat the full description of any recurring character,
  because each image is generated separately.
- Do not ask for text, captions, logos or watermarks in the image.
"""


class StoryboardError(Exception):
    """Storyboard generation failed. The message is safe to show to the user."""


def build_prompt(request: StoryboardRequest) -> str:
    words_per_scene = TARGET_TOTAL_WORDS // request.scene_count
    return (
        f"Topic: {request.topic}\n\n"
        f"Write exactly {request.scene_count} scenes, numbered from 1. "
        f"Each narration should be about {words_per_scene} words."
    )


def parse_scenes(text: str | None, scene_count: int) -> list[Scene]:
    """Check Gemini's reply. Raises ValueError if it is not a usable storyboard."""
    scenes = SCENE_LIST.validate_json(text or "")
    if len(scenes) != scene_count:
        raise ValueError(f"expected {scene_count} scenes, got {len(scenes)}")

    total_words = sum(len(scene.narration.split()) for scene in scenes)
    if total_words > MAX_TOTAL_WORDS:
        raise ValueError(f"narration is too long: {total_words} words")

    # The list order is the story order, so number the scenes from it.
    return [
        scene.model_copy(update={"scene_number": number})
        for number, scene in enumerate(scenes, start=1)
    ]


def create_client() -> genai.Client:
    if not settings.gemini_api_key:
        raise StoryboardError("The Gemini API key is missing. Add GEMINI_API_KEY to backend/.env.")
    return genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=ATTEMPTS_PER_MODEL),
        ),
    )


def generate_storyboard(
    request: StoryboardRequest, client: genai.Client | None = None
) -> list[Scene]:
    """Ask each configured model in turn and return the first usable storyboard."""
    client = client or create_client()
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=list[Scene],
    )

    got_unusable_reply = False
    for model in settings.gemini_models:
        try:
            response = client.models.generate_content(
                model=model, contents=build_prompt(request), config=config
            )
            return parse_scenes(response.text, request.scene_count)
        except errors.APIError as error:
            if error.code in KEY_ERROR_CODES:
                raise StoryboardError(
                    "Gemini rejected the request. Check GEMINI_API_KEY in backend/.env."
                ) from error
            logger.warning("%s failed with status %s", model, error.code)
        except httpx2.TransportError as error:
            logger.warning("%s could not be reached: %s", model, type(error).__name__)
        except (ValidationError, ValueError) as error:
            got_unusable_reply = True
            logger.warning("%s returned an unusable storyboard: %s", model, error)

    if got_unusable_reply:
        raise StoryboardError("Gemini could not write this storyboard. Try rewording the topic.")
    raise StoryboardError("Gemini is busy or unreachable. Please try again in a minute.")
