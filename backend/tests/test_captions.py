import numpy as np
import pytest

from app.services.captions import (
    MAX_CHARACTERS,
    Caption,
    CaptionPainter,
    SpokenWord,
    plan_captions,
)

NARRATION = "Messi or Ronaldo? Football fans have argued about it for nearly two decades."


def spoken(text, gap=0.5):
    words = [word.strip(".,?!") for word in text.split()]
    return [SpokenWord(word, index * gap) for index, word in enumerate(words)]


def test_each_phrase_starts_when_its_first_word_is_spoken():
    captions = plan_captions(NARRATION, spoken(NARRATION))
    assert captions == [
        Caption("Messi or Ronaldo?", 0.0),
        Caption("Football fans have argued about", 1.5),
        Caption("it for nearly two decades.", 4.0),
    ]


@pytest.mark.parametrize(
    "text",
    [
        NARRATION,
        "Short.",
        "One sentence that is quite a lot longer than a single caption can hold on screen today.",
        "He scored 96.5 runs, then 96 more; that is what fans came to see!",
        "Supercalifragilisticexpialidocious-and-then-some-more words.",
    ],
)
def test_captions_keep_every_word_and_stay_short(text):
    captions = plan_captions(text, spoken(text))
    assert " ".join(caption.text for caption in captions) == text
    for caption in captions:
        assert len(caption.text) <= MAX_CHARACTERS or " " not in caption.text
    assert [c.start for c in captions] == sorted(c.start for c in captions)


def test_captions_break_at_commas_but_not_after_one_word():
    text = "So, in the final at Ahmedabad, India beat New Zealand."
    assert [caption.text for caption in plan_captions(text, spoken(text))] == [
        "So, in the final at Ahmedabad,",
        "India beat New Zealand.",
    ]


def test_unmatched_words_do_not_break_the_timing():
    captions = plan_captions("Yes. No.", [SpokenWord("???", 0.0), SpokenWord("No", 2.0)])
    assert captions == [Caption("Yes.", 0.0), Caption("No.", 2.0)]


def test_caption_is_drawn_only_after_its_start():
    painter = CaptionPainter([Caption("Hello", 1.0)], (640, 360))
    black = np.zeros((360, 640, 3), dtype=np.uint8)
    assert painter.paint(black, 0.5).max() == 0
    assert painter.paint(black, 1.0).max() == 255
    assert black.max() == 0


def test_very_long_text_stays_inside_the_video():
    painter = CaptionPainter([Caption("W" * 60, 0.0)], (1280, 720))
    grey = np.full((720, 1280, 3), 128, dtype=np.uint8)
    painted = painter.paint(grey, 0)
    assert (painted[:, :40] == 128).all() and (painted[:, -40:] == 128).all()
