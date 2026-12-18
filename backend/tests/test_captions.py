import numpy as np
import pytest

from app.services.captions import (
    HIGHLIGHT,
    load_captions,
    save_timing,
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
    assert [(c.text, c.start) for c in captions] == [
        ("Messi or Ronaldo?", 0.0),
        ("Football fans have argued about", 1.5),
        ("it for nearly two decades.", 4.0),
    ]
    assert captions[1].word_starts == (1.5, 2.0, 2.5, 3.0, 3.5)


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
    assert [(c.text, c.start) for c in captions] == [("Yes.", 0.0), ("No.", 2.0)]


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


def test_the_word_being_spoken_is_highlighted():
    caption = Caption("Hi there", 1.0, (1.0, 2.0))
    painter = CaptionPainter([caption], (640, 360))
    black = np.zeros((360, 640, 3), dtype=np.uint8)

    def amber_columns(frame):
        amber = (frame[:, :, 0] > 200) & (frame[:, :, 1] > 140) & (frame[:, :, 2] < 90)
        return np.nonzero(amber.any(axis=0))[0]

    first, second = amber_columns(painter.paint(black, 1.5)), amber_columns(painter.paint(black, 2.5))
    assert len(first) and len(second)
    assert first.max() < second.min()  # "Hi" lights up first, then "there"
    assert HIGHLIGHT[:3] == (255, 178, 36)


def test_word_times_are_saved_and_phrased_for_the_video_shape(tmp_path):
    text = "One sentence that is quite a lot longer than a phone screen can hold."
    path = tmp_path / "scene.json"
    save_timing(text, spoken(text), path)
    wide, narrow = load_captions(path), load_captions(path, max_characters=20)
    assert len(narrow) > len(wide)
    assert all(len(c.text) <= 20 or " " not in c.text for c in narrow)


def test_old_caption_files_still_load(tmp_path):
    path = tmp_path / "old.json"
    path.write_text('[{"text": "Hello.", "start": 0.1}]')
    assert load_captions(path) == [Caption("Hello.", 0.1)]
