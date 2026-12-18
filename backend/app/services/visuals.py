"""Turns visual prompts into images using Pollinations.ai.

Without a key, Pollinations allows one image every 45 seconds per network. Requests are
made one at a time, and when told to wait we wait exactly as long as the service asks.
"""

import asyncio
import io
import logging
import time
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image

logger = logging.getLogger(__name__)

API_URL = "https://image.pollinations.ai/prompt/"
REQUEST_TIMEOUT_SECONDS = 60
MAX_SECONDS_PER_IMAGE = 240
DEFAULT_WAIT_SECONDS = 15

_one_request_at_a_time = asyncio.Lock()


class VisualError(Exception):
    """An image could not be made. The message is safe to show to the user."""


async def create_image(
    visual_prompt: str, seed: int, destination: Path, size: tuple[int, int] = (1280, 720)
) -> None:
    """Save one image. Different seeds give different images for similar prompts."""
    async with _one_request_at_a_time:
        deadline = time.monotonic() + MAX_SECONDS_PER_IMAGE
        while True:
            content, wait_seconds = await asyncio.to_thread(_request_image, visual_prompt, seed, size)
            if content and _save_image(content, destination):
                return
            if time.monotonic() + wait_seconds > deadline:
                raise VisualError("The image service is too busy right now. Please try again.")
            await asyncio.sleep(wait_seconds)


def _request_image(
    visual_prompt: str, seed: int, size: tuple[int, int]
) -> tuple[bytes | None, int]:
    """Return the image bytes, or None and how many seconds to wait before retrying."""
    try:
        response = requests.get(
            API_URL + quote(visual_prompt, safe=""),
            params={"width": size[0], "height": size[1], "seed": seed},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as error:
        logger.warning("Image request failed: %s", type(error).__name__)
        return None, DEFAULT_WAIT_SECONDS

    if response.ok:
        return response.content, DEFAULT_WAIT_SECONDS

    retry_after = response.headers.get("Retry-After", "")
    # Pollinations uses 402 for its free limit, and only then sends Retry-After.
    can_retry = retry_after.isdigit() or response.status_code == 429 or response.status_code >= 500
    if not can_retry:
        logger.warning("Image request rejected with status %s", response.status_code)
        raise VisualError("The image service rejected this visual prompt. Try rewording it.")
    return None, int(retry_after) + 1 if retry_after.isdigit() else DEFAULT_WAIT_SECONDS


def _save_image(content: bytes, destination: Path) -> bool:
    """Save as JPEG. Returns False if the content is not a complete image."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            picture = image.convert("RGB")
    except (OSError, SyntaxError):
        logger.warning("Image service returned a damaged image")
        return False
    partial = destination.with_suffix(".part")
    picture.save(partial, format="JPEG", quality=95)
    partial.replace(destination)
    return True
