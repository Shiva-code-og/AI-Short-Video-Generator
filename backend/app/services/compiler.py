"""Joins scene pictures or clips and voiceovers into one MP4 using MoviePy and FFmpeg."""

import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np
from moviepy import AudioFileClip, VideoClip, VideoFileClip, concatenate_videoclips, vfx
from PIL import Image, ImageOps
from proglog import ProgressBarLogger

from app.services.assets import SceneAssets
from app.services.captions import CaptionPainter, load_captions

logger = logging.getLogger(__name__)

SIZE = (1280, 720)
FPS = 24
TRANSITION_SECONDS = 0.5
ZOOM = 0.08  # how much closer the camera gets during a scene

# By default the encoder uses a thread per CPU core, and each one holds several frames in
# memory. These settings let a video render on a small server with 512 MB.
ENCODER_PRESET = "veryfast"
ENCODER_THREADS = 2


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
) -> None:
    """Render the scenes in order. Each scene lasts exactly as long as its voiceover."""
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
            if scene.image.suffix == ".mp4":
                source = VideoFileClip(str(scene.image), audio=False)
                opened.append(source)
                clip = _moving_clip(source, voice.duration, last_frame)
            else:
                clip = _scene_clip(scene.image, voice.duration, index % 2 == 0, last_frame)
            # Taken before captions are added, so old captions do not show in the transition.
            last_frame = clip.get_frame(clip.duration)
            painter = CaptionPainter(load_captions(scene.captions), SIZE)
            clips.append(_with_captions(clip, painter).with_audio(voice))

        video = concatenate_videoclips(clips).with_effects([vfx.FadeOut(TRANSITION_SECONDS)])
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


def _with_captions(clip: VideoClip, painter: CaptionPainter) -> VideoClip:
    return clip.transform(lambda get_frame, time: painter.paint(get_frame(time), time))


def _moving_clip(
    source: VideoFileClip, duration: float, previous_frame: np.ndarray | None
) -> VideoClip:
    """A generated clip, fitted to the screen and slowed or sped up to last `duration`."""
    width, height = SIZE
    scale = max(width / source.w, height / source.h)
    fitted = source.resized(scale).cropped(
        x_center=source.w * scale / 2, y_center=source.h * scale / 2, width=width, height=height
    )
    timed = fitted.with_effects([vfx.MultiplySpeed(final_duration=duration)])
    transition = min(TRANSITION_SECONDS, duration / 2)
    last_time = duration - 1 / FPS

    def frame_at(time: float) -> np.ndarray:
        frame = timed.get_frame(min(time, last_time))
        if previous_frame is not None and time < transition:
            amount = time / transition
            frame = (previous_frame * (1 - amount) + frame * amount).astype(np.uint8)
        return frame

    return VideoClip(frame_at, duration=duration)


def _scene_clip(
    image_path: Path, duration: float, zoom_in: bool, previous_frame: np.ndarray | None
) -> VideoClip:
    """A slow zoom over one image, blending in from the previous scene's last frame."""
    with Image.open(image_path) as image:
        picture = ImageOps.fit(image.convert("RGB"), SIZE, Image.Resampling.LANCZOS)
    width, height = SIZE
    transition = min(TRANSITION_SECONDS, duration / 2)

    def frame_at(time: float) -> np.ndarray:
        progress = min(time / duration, 1.0)
        zoom = ZOOM * (progress if zoom_in else 1 - progress)
        # Zoom towards the bottom right, so the image service's credit there stays visible.
        visible_area = (width * zoom, height * zoom, width, height)
        frame = np.asarray(picture.resize(SIZE, Image.Resampling.BICUBIC, box=visible_area))

        if previous_frame is not None and time < transition:
            amount = time / transition
            frame = (previous_frame * (1 - amount) + frame * amount).astype(np.uint8)
        return frame

    return VideoClip(frame_at, duration=duration)
