"""Turns visual prompts into short video clips with real motion.

Two free models run on Hugging Face's shared GPUs, tried in order:
1. Wan 2.2 brings a starting picture to life. The best quality, up to 5 seconds a clip.
2. LTX-Video makes a clip straight from the text. Faster, up to 8.5 seconds a clip.
Both share one free allowance of a few minutes of GPU time a day, more with a free HF_TOKEN.
"""

import asyncio
import logging
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

import httpx
from gradio_client import Client, handle_file
from gradio_client.exceptions import AppError
from PIL import Image

from app.config import settings

logger = logging.getLogger(__name__)

WAN_SPACE = "zerogpu-aoti/wan2-2-fp8da-aoti-faster"
WAN_SECONDS = (1.0, 5.0)
LTX_SPACE = "Lightricks/ltx-video-distilled"
LTX_SECONDS = (2.0, 8.5)
TIMEOUT_SECONDS = 300
ATTEMPTS = 2
NEGATIVE_PROMPT = (
    "worst quality, inconsistent motion, blurry, jittery, distorted, deformed, text, watermark"
)
# The free picture service puts a small credit in the bottom-right corner. Cut it off before
# animating, so the video model does not copy it.
CREDIT_STRIP = 0.07


class ClipError(Exception):
    """A clip could not be made. The message is safe to show to the user."""


class _QuotaUsedUp(Exception):
    pass


async def create_clip(
    visual_prompt: str,
    seed: int,
    seconds: float,
    destination: Path,
    size: tuple[int, int] = (1024, 576),
    start_image: Path | None = None,
) -> None:
    """Save one clip about `seconds` long. The video step fits it to the voice exactly.

    With a starting picture, Wan 2.2 is tried first; LTX-Video is the backup.
    """
    models: list[tuple[str, Callable[[], str]]] = []
    if start_image is not None:
        wan_seconds = _within(seconds, WAN_SECONDS)
        models.append(("Wan 2.2", lambda: _wan(visual_prompt, seed, wan_seconds, start_image)))
    ltx_seconds = _within(seconds, LTX_SECONDS)
    models.append(("LTX-Video", lambda: _ltx(visual_prompt, seed, ltx_seconds, size)))

    for name, generate in models:
        try:
            result = await _try(name, generate)
        except _QuotaUsedUp as error:
            # Both models share the same daily allowance, so there is no point trying the next.
            raise ClipError(
                "The free video service's daily limit is used up. Try again later, "
                "choose AI pictures instead, or add a free HF_TOKEN to backend/.env."
            ) from error
        if result is not None:
            partial = destination.with_suffix(".part")
            shutil.copyfile(result, partial)
            partial.replace(destination)
            return
    raise ClipError("The free video service did not respond. Please try again.")


async def _try(name: str, generate: Callable[[], str]) -> str | None:
    """Run one model a couple of times. Returns the clip's path, or None if it kept failing."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return await asyncio.wait_for(asyncio.to_thread(generate), TIMEOUT_SECONDS)
        except AppError as error:
            if _is_quota_error(error):
                raise _QuotaUsedUp from error
            logger.warning("%s attempt %s failed: %s", name, attempt, str(error)[:200])
        except (httpx.HTTPError, asyncio.TimeoutError, ValueError, OSError) as error:
            logger.warning("%s attempt %s failed: %s", name, attempt, type(error).__name__)
    return None


def _within(seconds: float, limits: tuple[float, float]) -> float:
    return round(min(max(seconds, limits[0]), limits[1]), 1)


def _client(space: str) -> Client:
    return Client(space, token=settings.hf_token or None, verbose=False)


def _wan(visual_prompt: str, seed: int, seconds: float, start_image: Path) -> str:
    with tempfile.TemporaryDirectory() as folder:
        cropped = Path(folder) / "start.jpg"
        with Image.open(start_image) as image:
            keep = round(image.height * (1 - CREDIT_STRIP))
            image.convert("RGB").crop((0, 0, image.width, keep)).save(cropped, quality=95)
        video, _ = _client(WAN_SPACE).predict(
            input_image=handle_file(str(cropped)),
            prompt=visual_prompt,
            steps=6,
            negative_prompt=NEGATIVE_PROMPT,
            duration_seconds=seconds,
            guidance_scale=1,
            guidance_scale_2=1,
            seed=seed,
            randomize_seed=False,
            api_name="/generate_video",
        )
    return video if isinstance(video, str) else video["video"]


def _ltx(visual_prompt: str, seed: int, seconds: float, size: tuple[int, int]) -> str:
    video, _ = _client(LTX_SPACE).predict(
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
