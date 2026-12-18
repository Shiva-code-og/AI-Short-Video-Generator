"""Joins scene pictures or clips and voiceovers into one MP4 using MoviePy and FFmpeg."""

import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np
from moviepy import (
    AudioFileClip,
    CompositeAudioClip,
    VideoClip,
    VideoFileClip,
    afx,
    concatenate_videoclips,
    vfx,
)
from moviepy.audio.AudioClip import AudioArrayClip, AudioClip
from PIL import Image, ImageOps
from proglog import ProgressBarLogger

from app.services.assets import SceneAssets
from app.services.captions import CaptionPainter, TitlePainter, load_captions

logger = logging.getLogger(__name__)

FPS = 24
TRANSITION_SECONDS = 0.5
ZOOM = 0.08  # how much closer the camera gets during a scene

# By default the encoder uses a thread per CPU core, and each one holds several frames in
# memory. These settings let a video render on a small server with 512 MB.
ENCODER_PRESET = "veryfast"
ENCODER_THREADS = 2

# Background music sits well under the voice. A soft whoosh marks each scene change.
MUSIC_VOLUME = 0.16
WHOOSH_VOLUME = 0.35
WHOOSH_SECONDS = 0.7
TITLE_SECONDS = 3.0
# Sound that comes with a clip, such as from Google Veo, plays quietly under the voice.
CLIP_SOUND_VOLUME = 0.3
PICTURE_SUFFIXES = {".jpg", ".jpeg", ".png"}
AUDIO_FPS = 44_100


class VideoError(Exception):
    """The video could not be rendered. The message is safe to show to the user."""


class _RenderProgress(ProgressBarLogger):
    """Passes MoviePy's frame count on as a percentage."""

    def __init__(self, on_progress: Callable[[int], None]):
        super().__init__()
        self._on_progress = on_progress

    def bars_callback(self, bar, attr, value, old_value=None):
        total = self.bars[bar]["total"]
        if bar == "frame_index" and attr == "index" and total:
            self._on_progress(min(100, round(100 * value / total)))


def compile_video(
    scenes: list[SceneAssets],
    destination: Path,
    on_progress: Callable[[int], None] = lambda percent: None,
    music: Path | None = None,
    title: str = "",
    size: tuple[int, int] = (1280, 720),
) -> None:
    """Render the scenes in order. Each scene lasts exactly as long as its voiceover.

    Optional extras: background music under the voice, and a title over the opening.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(f"{destination.stem}.part.mp4")
    partial_audio = destination.with_name(f"{destination.stem}.part.m4a")
    opened: list[AudioFileClip | VideoFileClip] = []
    try:
        clips = []
        last_frame = None
        for index, scene in enumerate(scenes):
            voice = AudioFileClip(str(scene.audio))
            opened.append(voice)
            sound = voice
            if scene.image.suffix.lower() not in PICTURE_SUFFIXES:
                source = VideoFileClip(str(scene.image))
                opened.append(source)
                clip, clip_sound = _moving_clip(source, voice.duration, last_frame, size)
                if clip_sound is not None:
                    quiet = clip_sound.with_effects([afx.MultiplyVolume(CLIP_SOUND_VOLUME)])
                    sound = CompositeAudioClip([voice, quiet]).with_duration(voice.duration)
            else:
                clip = _scene_clip(
                    scene.image, voice.duration, index % 2 == 0, last_frame, size
                )
            # Taken before captions are added, so old captions do not show in the transition.
            last_frame = clip.get_frame(clip.duration)
            characters = 38 if size[0] >= size[1] else 20
            painter = CaptionPainter(load_captions(scene.captions, characters), size)
            clips.append(_with_painter(clip, painter).with_audio(sound))

        video = concatenate_videoclips(clips)
        if title:
            video = _with_painter(video, TitlePainter(title, size, TITLE_SECONDS))
        video = _with_sound(video, [clip.duration for clip in clips], music, opened)
        video = video.with_effects([vfx.FadeOut(TRANSITION_SECONDS)])
        video.write_videofile(
            str(partial),
            fps=FPS,
            codec="libx264",
            audio_codec="aac",
            preset=ENCODER_PRESET,
            threads=ENCODER_THREADS,
            temp_audiofile=str(partial_audio),
            # yuv420p plays in every browser; faststart lets playback begin before the
            # whole file has downloaded.
            ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"],
            logger=_RenderProgress(on_progress),
        )
        partial.replace(destination)
    except (OSError, ValueError) as error:
        logger.exception("Rendering failed")
        raise VideoError("The video could not be rendered. Please try again.") from error
    finally:
        for media in opened:
            media.close()
        partial.unlink(missing_ok=True)
        partial_audio.unlink(missing_ok=True)


def _with_painter(clip: VideoClip, painter: CaptionPainter | TitlePainter) -> VideoClip:
    return clip.transform(lambda get_frame, time: painter.paint(get_frame(time), time))


def _with_sound(
    video: VideoClip, scene_lengths: list[float], music: Path | None, opened: list
) -> VideoClip:
    """Add a whoosh at each scene change, and quiet looping music, under the voices."""
    layers = [video.audio]
    start = 0.0
    for length in scene_lengths[:-1]:
        start += length
        layers.append(_whoosh().with_start(max(0.0, start - WHOOSH_SECONDS / 2)))
    if music is not None:
        track = AudioFileClip(str(music))
        opened.append(track)
        layers.append(
            track.with_effects(
                [
                    afx.AudioLoop(duration=video.duration),
                    afx.MultiplyVolume(MUSIC_VOLUME),
                    afx.AudioFadeIn(1.5),
                    afx.AudioFadeOut(2.0),
                ]
            )
        )
    return video.with_audio(CompositeAudioClip(layers).with_duration(video.duration))


def _whoosh() -> AudioArrayClip:
    """A soft swoosh made from filtered noise that swells and fades."""
    count = int(WHOOSH_SECONDS * AUDIO_FPS)
    noise = np.random.default_rng(7).standard_normal(count)
    # Smoothing the noise removes the hiss and leaves a soft rush of air.
    smooth = np.convolve(noise, np.ones(40) / 40, mode="same")
    swell = np.sin(np.linspace(0, np.pi, count)) ** 2
    sound = smooth * swell
    sound = sound / np.abs(sound).max() * WHOOSH_VOLUME
    return AudioArrayClip(np.column_stack([sound, sound]), fps=AUDIO_FPS)


def _moving_clip(
    source: VideoFileClip,
    duration: float,
    previous_frame: np.ndarray | None,
    size: tuple[int, int],
) -> tuple[VideoClip, AudioClip | None]:
    """A clip fitted to the screen and lasting exactly `duration`, plus its own sound if any.

    A clip long enough is trimmed, keeping its natural speed and sound. A shorter one is
    slowed down to fit, while its sound plays at normal speed, since slowed sound distorts.
    """
    width, height = size
    scale = max(width / source.w, height / source.h)
    fitted = source.resized(scale).cropped(
        x_center=source.w * scale / 2, y_center=source.h * scale / 2, width=width, height=height
    )
    if source.duration >= duration:
        timed = fitted.subclipped(0, duration)
        sound = timed.audio
    else:
        timed = fitted.without_audio().with_effects([vfx.MultiplySpeed(final_duration=duration)])
        sound = source.audio
    transition = min(TRANSITION_SECONDS, duration / 2)
    last_time = duration - 1 / FPS

    def frame_at(time: float) -> np.ndarray:
        frame = timed.get_frame(min(time, last_time))
        if previous_frame is not None and time < transition:
            amount = time / transition
            frame = (previous_frame * (1 - amount) + frame * amount).astype(np.uint8)
        return frame

    return VideoClip(frame_at, duration=duration), sound


def _scene_clip(
    image_path: Path,
    duration: float,
    zoom_in: bool,
    previous_frame: np.ndarray | None,
    size: tuple[int, int],
) -> VideoClip:
    """A slow zoom over one image, blending in from the previous scene's last frame."""
    with Image.open(image_path) as image:
        picture = ImageOps.fit(image.convert("RGB"), size, Image.Resampling.LANCZOS)
    width, height = size
    transition = min(TRANSITION_SECONDS, duration / 2)

    def frame_at(time: float) -> np.ndarray:
        progress = min(time / duration, 1.0)
        zoom = ZOOM * (progress if zoom_in else 1 - progress)
        # Zoom towards the bottom right, so the image service's credit there stays visible.
        visible_area = (width * zoom, height * zoom, width, height)
        frame = np.asarray(picture.resize(size, Image.Resampling.BICUBIC, box=visible_area))

        if previous_frame is not None and time < transition:
            amount = time / transition
            frame = (previous_frame * (1 - amount) + frame * amount).astype(np.uint8)
        return frame

    return VideoClip(frame_at, duration=duration)
