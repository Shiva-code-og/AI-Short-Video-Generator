"""Turns visual prompts into short video clips with real motion.

Uses the public LTX-Video demo on Hugging Face, which runs on free shared GPUs. The free
allowance is a few minutes of GPU time a day: more with a free HF_TOKEN than without one.
"""

import asyncio
import logging
import shutil
from pathlib import Path

import httpx
from gradio_client import Client
from gradio_client.exceptions import AppError

from app.config import settings

logger = logging.getLogger(__name__)

SPACE = "Lightricks/ltx-video-distilled"
MIN_SECONDS, MAX_SECONDS = 2.0, 8.5
TIMEOUT_SECONDS = 300
ATTEMPTS = 2
NEGATIVE_PROMPT = (
    "worst quality, inconsistent motion, blurry, jittery, distorted, deformed, text, watermark"
)


class ClipError(Exception):
    """A clip could not be made. The message is safe to show to the user."""


async def create_clip(
    visual_prompt: str,
    seed: int,
    seconds: float,
    destination: Path,
    size: tuple[int, int] = (1024, 576),
) -> None:
    """Save one clip about `seconds` long. The video step fits it to the voice exactly."""
    seconds = round(min(max(seconds, MIN_SECONDS), MAX_SECONDS), 1)
    for attempt in range(1, ATTEMPTS + 1):
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(_generate, visual_prompt, seed, seconds, size), TIMEOUT_SECONDS
            )
            break
        except AppError as error:
            if _is_quota_error(error):
                raise ClipError(
                    "The free video service's daily limit is used up. Try again later, "
                    "choose AI pictures instead, or add a free HF_TOKEN to backend/.env."
                ) from error
            logger.warning("Clip attempt %s failed: %s", attempt, str(error)[:200])
        except (httpx.HTTPError, asyncio.TimeoutError, ValueError) as error:
            logger.warning("Clip attempt %s failed: %s", attempt, type(error).__name__)
    else:
        raise ClipError("The free video service did not respond. Please try again.")

    partial = destination.with_suffix(".part")
    shutil.copyfile(result, partial)
    partial.replace(destination)


def _generate(visual_prompt: str, seed: int, seconds: float, size: tuple[int, int]) -> str:
    client = Client(SPACE, token=settings.hf_token or None, verbose=False)
    video, _ = client.predict(
        prompt=visual_prompt,
        negative_prompt=NEGATIVE_PROMPT,
        input_image_filepath=None,
        input_video_filepath=None,
        height_ui=size[1],
        width_ui=size[0],
        mode="text-to-video",
        duration_ui=seconds,
        ui_frames_to_use=9,
        seed_ui=seed,
        randomize_seed=False,
        ui_guidance_scale=1,
        improve_texture_flag=True,
        api_name="/text_to_video",
    )
    return video["video"]


def _is_quota_error(error: AppError) -> bool:
    message = str(error).lower()
    return "quota" in message or "runs limit" in message
