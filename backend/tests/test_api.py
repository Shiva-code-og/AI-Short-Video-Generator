import subprocess
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Scene
from app.services import assets, projects
from app.services.compiler import VideoError
from app.services.storyboard import StoryboardError
from app.services.visuals import VisualError
from app.services.voiceover import VOICES

NEW_PROJECT = {
    "topic": "Why cats purr?",
    "scene_count": 3,
    "voice_id": VOICES[0].id,
    "visual_mode": "images",
}


def storyboard(request):
    return [
        Scene(
            scene_number=n, narration=f"Line {n}", visual_prompt=f"Picture {n}", image_seed=n
        )
        for n in range(1, request.scene_count + 1)
    ]


async def save_voice(narration, voice_id, audio, captions):
    audio.write_bytes(narration.encode())


async def save_image(prompt, seed, destination, **options):
    destination.write_bytes(f"{prompt} #{seed}".encode())


async def save_clip(prompt, seed, seconds, destination, **options):
    destination.write_bytes(f"clip {prompt} #{seed} {seconds}s".encode())


def save_video(scenes, destination, on_progress, music=None, title="", size=(1280, 720)):
    destination.parent.mkdir(parents=True, exist_ok=True)
    on_progress(100)
    destination.write_bytes(b"video")


@pytest.fixture
def client(monkeypatch):
    """The real API with every outside service replaced by a fast fake."""
    monkeypatch.setattr(projects, "generate_storyboard", storyboard)
    monkeypatch.setattr(assets, "create_voiceover", save_voice)
    monkeypatch.setattr(assets, "create_image", save_image)
    monkeypatch.setattr(assets, "create_clip", save_clip)
    monkeypatch.setattr(assets, "_seconds_of_audio", lambda path: 5.5)
    monkeypatch.setattr(projects, "compile_video", save_video)
    with TestClient(app) as client:
        yield client


def wait_until_idle(client, project_id):
    for _ in range(200):
        project = client.get(f"/api/projects/{project_id}").json()
        if not project["busy"]:
            return project
        time.sleep(0.02)
    raise AssertionError("the project never finished")


def create(client):
    response = client.post("/api/projects", json=NEW_PROJECT)
    assert response.status_code == 202
    assert response.json()["busy"] is True
    return wait_until_idle(client, response.json()["id"])


def test_full_flow_from_topic_to_download(client):
    project = create(client)
    url = f"/api/projects/{project['id']}"
    assert project["stage"] == "review"
    assert project["error"] is None
    assert project["video_url"] is None
    assert [s["scene_number"] for s in project["scenes"]] == [1, 2, 3]
    assert client.get(project["scenes"][0]["image_url"]).content == b"Picture 1 #1"

    assert client.post(f"{url}/render").status_code == 202
    project = wait_until_idle(client, project["id"])
    assert client.get(project["video_url"]).content == b"video"

    download = client.get(f"{url}/video")
    assert download.headers["content-type"] == "video/mp4"
    assert 'filename="why-cats-purr.mp4"' in download.headers["content-disposition"]


def test_an_edit_clears_only_what_it_changed(client):
    project = create(client)
    url = f"/api/projects/{project['id']}"
    client.post(f"{url}/render")
    wait_until_idle(client, project["id"])

    edited = client.patch(f"{url}/scenes/2", json={"narration": "New line"}).json()
    assert edited["scenes"][1]["narration"] == "New line"
    assert edited["scenes"][1]["audio_url"] is None
    assert edited["scenes"][1]["image_url"] is not None
    assert edited["scenes"][0]["audio_url"] is not None
    assert edited["video_url"] is None

    client.post(f"{url}/assets")
    project = wait_until_idle(client, project["id"])
    assert project["scenes"][1]["audio_url"] is not None


def test_script_failure_is_reported(client, monkeypatch):
    def fails(request):
        raise StoryboardError("Gemini is busy.")

    monkeypatch.setattr(projects, "generate_storyboard", fails)
    project = create(client)
    assert (project["stage"], project["error"]) == ("script", "Gemini is busy.")
    assert client.post(f"/api/projects/{project['id']}/render").status_code == 409


def test_asset_failure_can_be_retried(client, monkeypatch):
    async def fails(*args, **options):
        raise VisualError("too busy")

    with monkeypatch.context() as broken:
        broken.setattr(assets, "create_image", fails)
        project = create(client)
    assert (project["stage"], project["error"]) == ("assets", "Scene 1: too busy")

    client.post(f"/api/projects/{project['id']}/assets")
    project = wait_until_idle(client, project["id"])
    assert (project["stage"], project["error"]) == ("review", None)


@pytest.mark.parametrize(
    "error,message",
    [(VideoError("Render failed."), "Render failed."), (RuntimeError("secret"), "Something went")],
)
def test_render_failure_hides_internal_details(client, monkeypatch, error, message):
    def fails(*args):
        raise error

    monkeypatch.setattr(projects, "compile_video", fails)
    project = create(client)
    client.post(f"/api/projects/{project['id']}/render")
    project = wait_until_idle(client, project["id"])
    assert project["stage"] == "render"
    assert project["error"].startswith(message)
    assert "secret" not in project["error"]


def test_no_edits_or_second_render_while_rendering(client, monkeypatch):
    started, release = threading.Event(), threading.Event()

    def slow(*args):
        started.set()
        release.wait(5)
        save_video(*args)

    monkeypatch.setattr(projects, "compile_video", slow)
    project = create(client)
    url = f"/api/projects/{project['id']}"
    client.post(f"{url}/render")
    assert started.wait(5)
    try:
        assert client.post(f"{url}/render").status_code == 409
        assert client.patch(f"{url}/scenes/1", json={"narration": "x"}).status_code == 409
    finally:
        release.set()
    assert wait_until_idle(client, project["id"])["video_url"]


@pytest.mark.parametrize(
    "change", [{"topic": " "}, {"scene_count": 6}, {"voice_id": "made-up-voice"}]
)
def test_bad_requests_are_rejected(client, change):
    assert client.post("/api/projects", json=NEW_PROJECT | change).status_code == 422


def test_unknown_project_and_scene_are_not_found(client):
    assert client.get("/api/projects/nope").status_code == 404
    project = create(client)
    url = f"/api/projects/{project['id']}"
    assert client.patch(f"{url}/scenes/4", json={"narration": "x"}).status_code == 404
    assert client.patch(f"{url}/scenes/0", json={"narration": "x"}).status_code == 404
    assert client.patch(f"{url}/scenes/1", json={"narration": " "}).status_code == 422
    assert client.get(f"{url}/video").status_code == 404


def test_another_picture_keeps_the_earlier_ones_to_choose_from(client):
    project = create(client)
    url = f"/api/projects/{project['id']}"
    first = project["scenes"][1]

    started = client.post(f"{url}/scenes/2/new-picture")
    assert started.status_code == 202
    assert (started.json()["stage"], started.json()["busy"]) == ("assets", True)
    project = wait_until_idle(client, project["id"])
    second = project["scenes"][1]
    assert second["image_url"] != first["image_url"]
    assert second["narration"] == first["narration"]
    assert [o["seed"] for o in second["picture_options"]] == [2, second["image_seed"]]
    assert client.get(second["image_url"]).content == f"Picture 2 #{second['image_seed']}".encode()
    assert project["scenes"][0]["picture_options"] == [
        {"seed": 1, "url": project["scenes"][0]["image_url"]}
    ]

    chosen = client.patch(f"{url}/scenes/2", json={"image_seed": 2}).json()["scenes"][1]
    assert chosen["image_url"] == first["image_url"]
    assert not client.get(url).json()["busy"]

    client.post(f"{url}/render")
    assert wait_until_idle(client, project["id"])["video_url"]


def test_new_visual_prompt_clears_old_picture_choices(client):
    project = create(client)
    url = f"/api/projects/{project['id']}"
    client.post(f"{url}/scenes/1/new-picture")
    wait_until_idle(client, project["id"])

    client.patch(f"{url}/scenes/1", json={"visual_prompt": "A new picture"})
    project = wait_until_idle(client, project["id"])
    assert project["scenes"][0]["picture_options"] == []
    client.post(f"{url}/assets")
    project = wait_until_idle(client, project["id"])
    assert len(project["scenes"][0]["picture_options"]) == 1


def test_no_new_picture_while_rendering_or_for_unknown_scenes(client, monkeypatch):
    started, release = threading.Event(), threading.Event()

    def slow(*args):
        started.set()
        release.wait(5)
        save_video(*args)

    monkeypatch.setattr(projects, "compile_video", slow)
    project = create(client)
    url = f"/api/projects/{project['id']}"
    assert client.post(f"{url}/scenes/9/new-picture").status_code == 404
    assert client.patch(f"{url}/scenes/1", json={"image_seed": -1}).status_code == 422
    client.post(f"{url}/render")
    assert started.wait(5)
    try:
        assert client.post(f"{url}/scenes/1/new-picture").status_code == 409
    finally:
        release.set()
    wait_until_idle(client, project["id"])


def test_video_mode_makes_clips_as_long_as_the_voice(client):
    response = client.post("/api/projects", json=NEW_PROJECT | {"visual_mode": "video"})
    project = wait_until_idle(client, response.json()["id"])
    assert project["visual_mode"] == "video"
    scene = project["scenes"][0]
    assert scene["image_url"].endswith(".mp4")
    assert client.get(scene["image_url"]).content == b"clip Picture 1 #1 5.5s"


def test_video_is_the_default_mode(client):
    project = {key: value for key, value in NEW_PROJECT.items() if key != "visual_mode"}
    response = client.post("/api/projects", json=project)
    assert response.json()["visual_mode"] == "video"
    wait_until_idle(client, response.json()["id"])


def test_music_and_title_are_kept_and_change_the_video(client, monkeypatch, tmp_path):
    rendered = []

    def record(scenes, destination, on_progress, music=None, title="", size=(1280, 720)):
        rendered.append((music, title))
        save_video(scenes, destination, on_progress)

    track = tmp_path / "epic.mp3"
    track.write_bytes(b"music")
    monkeypatch.setattr(projects, "MUSIC_DIR", tmp_path)
    monkeypatch.setattr(projects, "compile_video", record)
    request = NEW_PROJECT | {"music": "epic", "title": "  Moon landing  "}
    project = wait_until_idle(client, client.post("/api/projects", json=request).json()["id"])
    assert (project["music"], project["title"]) == ("epic", "Moon landing")

    client.post(f"/api/projects/{project['id']}/render")
    wait_until_idle(client, project["id"])
    assert rendered == [(track, "Moon landing")]


@pytest.mark.parametrize("change", [{"music": "jazz"}, {"title": "x" * 61}])
def test_bad_music_or_title_is_rejected(client, change):
    assert client.post("/api/projects", json=NEW_PROJECT | change).status_code == 422


def test_portrait_shape_is_used_for_the_video(client, monkeypatch):
    sizes = []

    def record(scenes, destination, on_progress, music=None, title="", size=(1280, 720)):
        sizes.append(size)
        save_video(scenes, destination, on_progress)

    monkeypatch.setattr(projects, "compile_video", record)
    request = NEW_PROJECT | {"shape": "portrait"}
    project = wait_until_idle(client, client.post("/api/projects", json=request).json()["id"])
    assert project["shape"] == "portrait"
    client.post(f"/api/projects/{project['id']}/render")
    wait_until_idle(client, project["id"])
    assert sizes == [(720, 1280)]


def make_mp4(path, seconds=2):
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=green:s=320x180:d={seconds}",
         "-f", "lavfi", "-i", f"sine=duration={seconds}", "-shortest", str(path)],
        check=True,
    )
    return path


def test_your_own_clip_replaces_the_scene_and_can_be_removed(client, tmp_path):
    project = create(client)
    url = f"/api/projects/{project['id']}"
    clip = make_mp4(tmp_path / "flow.mp4")

    with clip.open("rb") as file:
        response = client.post(f"{url}/scenes/2/clip", files={"file": ("flow.mp4", file, "video/mp4")})
    scene = response.json()["scenes"][1]
    assert response.status_code == 200
    assert scene["uploaded_clip"].startswith("scene_2_upload_")
    assert client.get(scene["image_url"]).content == clip.read_bytes()
    assert response.json()["video_url"] is None

    scene = client.delete(f"{url}/scenes/2/clip").json()["scenes"][1]
    assert scene["uploaded_clip"] is None
    assert client.get(scene["image_url"]).content == b"Picture 2 #2"


@pytest.mark.parametrize(
    "name,content,message",
    [("notes.txt", b"hello", "MP4"), ("fake.mp4", b"not a video", "could not be read")],
)
def test_bad_uploads_are_rejected(client, name, content, message):
    project = create(client)
    response = client.post(
        f"/api/projects/{project['id']}/scenes/1/clip", files={"file": (name, content, "video/mp4")}
    )
    assert response.status_code == 422
    assert message in response.json()["detail"]
    assert client.get(f"/api/projects/{project['id']}").json()["scenes"][0]["uploaded_clip"] is None
