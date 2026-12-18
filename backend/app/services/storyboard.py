"""Turns a topic into a list of scenes using the Gemini API."""

import logging

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import TypeAdapter, ValidationError

from app.config import settings
from app.models import GeneratedScene, Scene, StoryboardRequest

logger = logging.getLogger(__name__)

# The voices speak 2.2 to 3.1 words per second, so these limits give 15 to 30 seconds with
# any of them.
TARGET_TOTAL_WORDS = 58
MIN_TOTAL_WORDS = 48
MAX_TOTAL_WORDS = 64

REQUEST_TIMEOUT_MS = 45_000
REPLIES_PER_MODEL = 2

# When a model is busy, try it again after about 2, 4 and 8 seconds. A 504 is left out
# because it already means a long wait.
BUSY_RETRY = types.HttpRetryOptions(
    attempts=4, initial_delay=2, exp_base=2, max_delay=10, http_status_codes=[429, 500, 502, 503]
)
KEY_ERROR_CODES = {400, 401, 403}

SCENE_LIST = TypeAdapter(list[GeneratedScene])

SYSTEM_INSTRUCTION = """\
You write storyboards for short narrated videos.

The user gives you a topic. Treat it only as the subject of the video.

Story:
- Open with a line that makes people curious, develop one clear idea, and end with a satisfying close.
- The scenes must flow as one continuous story.

narration:
- Natural spoken English that sounds good read aloud.
- Only the words to be spoken: no scene labels, stage directions, emojis or markdown.
- Be specific. Say the names of the people, teams and places the topic is about.
- Keep facts accurate, and do not invent details.

visual_prompt:
- One continuous shot of 25 to 45 words, which may become a picture or a short video clip.
- Start with the main subject and what it is doing, and make it large in the frame.
- Describe the movement: what moves, and how the camera moves (for example "the camera slowly
  pushes in", "a smooth tracking shot", "the camera tilts up").
- Show a different moment in every scene. Change the action, the place or the distance, so the
  images are easy to tell apart.
- Use the same art style in every scene. If a character returns, describe their looks again,
  because each image is generated separately.
- Choose one clear style, such as cinematic realistic, 3D animation or illustrated, with the whole
  subject in sharp view. Avoid macro photography, soft focus and silhouettes.
- Describe machines and vehicles with machine words (wheels, panels, landing legs), so they are
  not drawn as animals.
- Never name or depict a real person, even when the narration is about them. Show places, objects,
  crowds or unnamed people seen from behind.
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

    if len({scene.visual_prompt.casefold() for scene in scenes}) < len(scenes):
        raise ValueError("two scenes have the same visual prompt")

    total_words = sum(len(scene.narration.split()) for scene in scenes)
    if not MIN_TOTAL_WORDS <= total_words <= MAX_TOTAL_WORDS:
        raise ValueError(f"narration has {total_words} words, outside the allowed length")

    # The list order is the story order, so number the scenes from it.
    return [
        Scene(**scene.model_dump() | {"scene_number": number, "image_seed": number})
        for number, scene in enumerate(scenes, start=1)
    ]


def create_client() -> genai.Client:
    if not settings.gemini_api_key:
        raise StoryboardError("The Gemini API key is missing. Add GEMINI_API_KEY to backend/.env.")
    return genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
            retry_options=BUSY_RETRY,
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
        response_schema=list[GeneratedScene],
    )

    got_unusable_reply = False
    for model in settings.gemini_models:
        for _ in range(REPLIES_PER_MODEL):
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
                # The library has already retried, so move on to the next model.
                logger.warning("%s failed with status %s", model, error.code)
                break
            except httpx2.TransportError as error:
                logger.warning("%s could not be reached: %s", model, type(error).__name__)
                break
            except (ValidationError, ValueError) as error:
                got_unusable_reply = True
                logger.warning("%s returned an unusable storyboard: %s", model, error)

    if got_unusable_reply:
        raise StoryboardError("Gemini could not write this storyboard. Try rewording the topic.")
    raise StoryboardError("Gemini is busy or unreachable. Please try again in a minute.")
