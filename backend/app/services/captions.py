"""Splits narration into short captions, times them to the voice and draws them."""

import json
import math
import re
import textwrap
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_FILE = Path(__file__).resolve().parent.parent / "fonts" / "InstrumentSans.ttf"
FONT_SIZE = 50
OUTLINE = 5
MAX_CHARACTERS = 38
MIN_CLAUSE_CHARACTERS = 12
# Distance from the bottom of the video. Leaves room for the image service's credit.
BOTTOM_MARGIN = 72
TITLE_OUTLINE = 7


@dataclass(frozen=True)
class SpokenWord:
    text: str
    start: float


@dataclass(frozen=True)
class Caption:
    text: str
    start: float


def plan_captions(narration: str, words: list[SpokenWord]) -> list[Caption]:
    """Give each short phrase the time its first word is spoken."""
    narration = " ".join(narration.split())

    # The voice service leaves out punctuation, so find each word's place in the narration.
    places = []
    position = 0
    for word in words:
        found = narration.find(word.text, position)
        if found >= 0:
            places.append((found, word.start))
            position = found + len(word.text)

    captions = []
    position = 0
    start = 0.0
    for phrase in _split_into_phrases(narration):
        begin = narration.index(phrase, position)
        position = begin + len(phrase)
        start = next((time for place, time in places if begin <= place < position), start)
        captions.append(Caption(text=phrase, start=start))
    return captions


def _split_into_clauses(text: str) -> list[str]:
    """Split at sentence ends, and at commas unless that leaves a very short piece."""
    clauses = []
    for sentence in re.split(r"(?<=[.?!])\s+", text):
        parts = re.split(r"(?<=[,;:])\s+", sentence)
        joined = [parts[0]]
        for part in parts[1:]:
            if min(len(joined[-1]), len(part)) < MIN_CLAUSE_CHARACTERS:
                joined[-1] += f" {part}"
            else:
                joined.append(part)
        clauses.extend(joined)
    return clauses


def _split_into_phrases(text: str) -> list[str]:
    phrases = []
    for clause in _split_into_clauses(text):
        count = math.ceil(len(clause) / MAX_CHARACTERS)
        # Use the narrowest width that still fits, so no phrase is left with a single word.
        for width in range(max(1, len(clause) // count), MAX_CHARACTERS + 1):
            lines = textwrap.wrap(
                clause, width, break_long_words=False, break_on_hyphens=False
            )
            if len(lines) <= count:
                break
        phrases.extend(lines)
    return phrases


def save_captions(captions: list[Caption], path: Path) -> None:
    path.write_text(json.dumps([asdict(caption) for caption in captions]), encoding="utf-8")


def load_captions(path: Path) -> list[Caption]:
    return [Caption(**item) for item in json.loads(path.read_text(encoding="utf-8"))]


class CaptionPainter:
    """Draws the right caption on each frame. Every caption is prepared once and reused."""

    def __init__(self, captions: list[Caption], video_size: tuple[int, int]):
        self._starts = [caption.start for caption in captions]
        self._pictures = [_draw_caption(caption.text, video_size) for caption in captions]

    def paint(self, frame: np.ndarray, time: float) -> np.ndarray:
        current = [index for index, start in enumerate(self._starts) if start <= time]
        if not current:
            return frame
        picture, left, top = self._pictures[current[-1]]
        image = Image.fromarray(frame)
        image.paste(picture, (left, top), picture)
        return np.asarray(image)


class TitlePainter:
    """Fades a large title in and out over the start of the video."""

    def __init__(self, text: str, video_size: tuple[int, int], seconds: float):
        self._seconds = seconds
        self._picture, self._left, self._top = _draw_title(text, video_size)
        self._alpha = self._picture.getchannel("A")

    def paint(self, frame: np.ndarray, time: float) -> np.ndarray:
        if time >= self._seconds:
            return frame
        fade = min(1.0, time / 0.4, (self._seconds - time) / 0.6)
        mask = self._alpha.point(lambda value: round(value * fade))
        image = Image.fromarray(frame)
        image.paste(self._picture, (self._left, self._top), mask)
        return np.asarray(image)


def _draw_title(text: str, video_size: tuple[int, int]) -> tuple[Image.Image, int, int]:
    """Up to two lines of large text, centred a little above the middle."""
    video_width, video_height = video_size
    lines = textwrap.wrap(text, 26) [:2]
    font = ImageFont.truetype(FONT_FILE, 84)
    font.set_variation_by_name("Bold")
    ascent, descent = font.getmetrics()
    line_height = ascent + descent
    widths = [font.getlength(line) + 2 * TITLE_OUTLINE for line in lines]
    picture = Image.new("RGBA", (math.ceil(max(widths)), line_height * len(lines) + 2 * TITLE_OUTLINE))
    draw = ImageDraw.Draw(picture)
    for index, line in enumerate(lines):
        draw.text(
            (picture.width / 2, TITLE_OUTLINE + index * line_height),
            line,
            font=font,
            anchor="ma",
            fill="white",
            stroke_width=TITLE_OUTLINE,
            stroke_fill=(15, 15, 18, 255),
        )
    left = (video_width - picture.width) // 2
    top = int(video_height * 0.42) - picture.height // 2
    return picture, left, top


def _draw_caption(text: str, video_size: tuple[int, int]) -> tuple[Image.Image, int, int]:
    """White text with a dark outline, which is readable on any picture."""
    video_width, video_height = video_size
    size = FONT_SIZE
    while True:
        font = ImageFont.truetype(FONT_FILE, size)
        font.set_variation_by_name("Bold")
        left, top, right, bottom = font.getbbox(text, stroke_width=OUTLINE)
        if right - left <= video_width * 0.9 or size <= 16:
            break
        size -= 2

    # Measure from the font itself, so captions stay on the same line whatever their letters.
    ascent, descent = font.getmetrics()
    height = ascent + descent + 2 * OUTLINE
    picture = Image.new("RGBA", (math.ceil(right - left), height))
    ImageDraw.Draw(picture).text(
        (-left, OUTLINE),
        text,
        font=font,
        fill="white",
        stroke_width=OUTLINE,
        stroke_fill=(15, 15, 18, 255),
    )
    return picture, (video_width - picture.width) // 2, video_height - BOTTOM_MARGIN - height
