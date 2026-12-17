import json
import subprocess

import pytest
from PIL import Image

from app.services.assets import SceneAssets
from app.services.captions import Caption, save_captions
from app.services.compiler import VideoError, compile_video


def make_scene(folder, number, seconds, size, color):
    audio = folder / f"{number}.mp3"
    image = folder / f"{number}.jpg"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=duration={seconds}", str(audio)],
        check=True,
    )
    Image.new("RGB", size, color).save(image)
    scene = SceneAssets(scene_number=number, audio=audio, image=image)
    save_captions([Caption(f"Scene {number}", 0.1)], scene.captions)
    return scene


def probe(path):
    command = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    return json.loads(subprocess.check_output(command))


def frame_color(video, seconds):
    """The average colour of the frame at a given time."""
    command = ["ffmpeg", "-v", "error", "-ss", str(seconds), "-i", str(video), "-frames:v", "1",
               "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    return tuple(subprocess.check_output(command))


def test_renders_a_video_that_matches_the_brief(tmp_path):
    scenes = [
        make_scene(tmp_path, 1, 1.5, (1024, 576), "red"),
        make_scene(tmp_path, 2, 2.5, (600, 900), "blue"),
    ]
    output = tmp_path / "output" / "video.mp4"
    progress = []

    compile_video(scenes, output, progress.append)

    info = probe(output)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert (video["width"], video["height"]) == (1280, 720)
    assert video["r_frame_rate"] == "24/1"
    assert (video["codec_name"], video["pix_fmt"]) == ("h264", "yuv420p")
    assert audio["codec_name"] == "aac"

    expected = sum(float(probe(s.audio)["format"]["duration"]) for s in scenes)
    assert float(info["format"]["duration"]) == pytest.approx(expected, abs=0.1)

    assert progress[-1] >= 99
    assert progress == sorted(progress)
    assert [p.name for p in output.parent.iterdir()] == ["video.mp4"]

    # The scene changes when its own voice starts, and the change is a blend.
    red, _, blue = frame_color(output, 1.4)
    assert red > 200 and blue < 50
    red, _, blue = frame_color(output, 1.8)
    assert 50 < red < 200 and 50 < blue < 200
    red, _, blue = frame_color(output, 2.5)
    assert red < 50 and blue > 200


@pytest.mark.parametrize("broken", ["audio", "image"])
def test_damaged_file_gives_a_clear_error(tmp_path, broken):
    scene = make_scene(tmp_path, 1, 1, (64, 36), "red")
    getattr(scene, broken).write_bytes(b"damaged")
    output = tmp_path / "output" / "video.mp4"
    with pytest.raises(VideoError, match="could not be rendered"):
        compile_video([scene], output)
    assert list(output.parent.iterdir()) == []
