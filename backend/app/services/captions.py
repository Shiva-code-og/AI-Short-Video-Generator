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
    # When each word of `text` (split at spaces) is spoken, for highlighting it.
    word_starts: tuple[float, ...] = ()


def plan_captions(
    narration: str, words: list[SpokenWord], max_characters: int = MAX_CHARACTERS
) -> list[Caption]:
    """Split the narration into short phrases, and time each word in them to the voice."""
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
    for phrase in _split_into_phrases(narration, max_characters):
        word_starts = []
        for token in phrase.split(" "):
            begin = narration.index(token, position)
            position = begin + len(token)
            # A word the voice service did not report keeps the previous word's time.
            start = next(
                (time for place, time in places if begin <= place < position), start
            )
            word_starts.append(start)
        captions.append(Caption(phrase, word_starts[0], tuple(word_starts)))
    return captions


def _split_into_clauses(text: str, max_characters: int = MAX_CHARACTERS) -> list[str]:
    """Split at sentence ends, and at commas unless that leaves a very short piece."""
    clauses = []
    for sentence in re.split(r"(?<=[.?!])\s+", text):
        parts = re.split(r"(?<=[,;:])\s+", sentence)
        joined = [parts[0]]
        for part in parts[1:]:
            short = min(len(joined[-1]), len(part)) < min(MIN_CLAUSE_CHARACTERS, max_characters // 2)
            if short:
                joined[-1] += f" {part}"
            else:
                joined.append(part)
        clauses.extend(joined)
    return clauses


def _split_into_phrases(text: str, max_characters: int = MAX_CHARACTERS) -> list[str]:
    phrases = []
    for clause in _split_into_clauses(text, max_characters):
        count = math.ceil(len(clause) / max_characters)
        # Use the narrowest width that still fits, so no phrase is left with a single word.
        for width in range(max(1, len(clause) // count), max_characters + 1):
            lines = textwrap.wrap(
                clause, width, break_long_words=False, break_on_hyphens=False
            )
            if len(lines) <= count:
                break
        phrases.extend(lines)
    return phrases


def save_timing(narration: str, words: list[SpokenWord], path: Path) -> None:
    """Keep the narration and its word times. Phrases are planned later, for the video's shape."""
    data = {"narration": narration, "words": [asdict(word) for word in words]}
    path.write_text(json.dumps(data), encoding="utf-8")


def load_captions(path: Path, max_characters: int = MAX_CHARACTERS) -> list[Caption]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):  # files from before word timing was kept
        return [Caption(item["text"], item["start"]) for item in data]
    words = [SpokenWord(**word) for word in data["words"]]
    return plan_captions(data["narration"], words, max_characters)


class CaptionPainter:
    """Draws the right caption on each frame, lighting up each word as it is spoken.

    Every version of every caption is drawn once at the start and reused.
    """

    def __init__(self, captions: list[Caption], video_size: tuple[int, int]):
        self._captions = captions
        self._pictures = [_draw_caption_versions(caption, video_size) for caption in captions]

    def paint(self, frame: np.ndarray, time: float) -> np.ndarray:
        current = [index for index, caption in enumerate(self._captions) if caption.start <= time]
        if not current:
            return frame
        caption = self._captions[current[-1]]
        spoken = sum(1 for start in caption.word_starts if start <= time)
        versions, left, top = self._pictures[current[-1]]
        picture = versions[max(0, spoken - 1)] if caption.word_starts else versions[0]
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


HIGHLIGHT = (255, 178, 36, 255)  # the app's amber, for the word being spoken


def _draw_caption_versions(
    caption: Caption, video_size: tuple[int, int]
) -> tuple[list[Image.Image], int, int]:
    """The caption drawn once per word, with that word highlighted (or once, plain)."""
    video_width, video_height = video_size
    tokens = caption.text.split(" ")
    size = FONT_SIZE
    while True:
        font = ImageFont.truetype(FONT_FILE, size)
        font.set_variation_by_name("Bold")
        space = font.getlength(" ")
        widths = [font.getlength(token) for token in tokens]
        total = sum(widths) + space * (len(tokens) - 1) + 2 * OUTLINE
        if total <= video_width * 0.9 or size <= 16:
            break
        size -= 2

    ascent, descent = font.getmetrics()
    height = ascent + descent + 2 * OUTLINE
    highlights = range(len(tokens)) if caption.word_starts else [None]
    versions = []
    for highlighted in highlights:
        picture = Image.new("RGBA", (math.ceil(total), height))
        draw = ImageDraw.Draw(picture)
        x = OUTLINE
        for index, (token, width) in enumerate(zip(tokens, widths)):
            draw.text(
                (x, OUTLINE),
                token,
                font=font,
                fill=HIGHLIGHT if index == highlighted else "white",
                stroke_width=OUTLINE,
                stroke_fill=(15, 15, 18, 255),
            )
            x += width + space
        versions.append(picture)
    bottom_margin = BOTTOM_MARGIN if video_width >= video_height else int(video_height * 0.2)
    top = video_height - bottom_margin - height
    return versions, (video_width - versions[0].width) // 2, top
