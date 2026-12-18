"""Makes the showcase videos through the app, a few clips a day.

Run from backend/:  python scripts/make_showcase.py

It starts the app, then makes each video in order in "best" mode (Wan 2.2). Free video time
runs out after a few clips a day, so a video is only rendered once every scene has a real
clip. Finished clips are kept in media/showcase_cache, so running again the next day
continues where it stopped. Finished videos are saved in media/showcase.
"""

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.models import Scene, VisualMode  # noqa: E402
from app.services.assets import image_path  # noqa: E402

API = "http://127.0.0.1:8765/api"
CACHE = settings.media_dir / "showcase_cache"
DONE = settings.media_dir / "showcase"
STYLE = "Cinematic realistic shot: "

VIDEOS = [
    {
        "name": "chandrayaan-3",
        "title": "Chandrayaan-3",
        "voice": "en-IN-PrabhatNeural",
        "music": "epic",
        "topic": "Chandrayaan-3, India's landing near the Moon's south pole",
        "scenes": [
            ("In July 2023, India's Chandrayaan-3 lifted off from Sriharikota, bound for the Moon.",
             "a tall white rocket lifts off from a seaside launch pad at dawn, bright orange flames "
             "and huge billowing clouds of smoke, the camera slowly tilts up following the rocket "
             "into the golden sky."),
            ("It was heading for the Moon's south pole region, where no one had landed before.",
             "a gold and silver spacecraft with solar panels flies over the grey cratered surface "
             "of the Moon, the camera tracks smoothly alongside it, black starry sky and the blue "
             "Earth in the distance."),
            ("On the twenty-third of August, the Vikram lander touched down safely.",
             "a gold and silver robotic spacecraft lander with four landing legs slowly descends "
             "and touches down on the grey cratered surface of the Moon, kicking up moon dust, the "
             "blue Earth on the horizon, the camera slowly circles around it."),
            ("Then the Pragyan rover rolled out to explore.",
             "a small six-wheeled robot rover shaped like a Mars rover, with a camera mast and a "
             "flat solar panel, slowly drives across the grey cratered surface of the Moon leaving "
             "wheel tracks, black starry sky, the camera slowly tracks alongside it."),
            ("India became the first to land there, and that day is now National Space Day.",
             "a huge crowd of happy people seen from behind with raised hands, bright golden and "
             "white fireworks bursting over a modern city skyline at night beside a glowing full "
             "moon, the camera slowly rises."),
        ],
    },
    {
        "name": "why-is-the-sun-hot",
        "title": "Why is the Sun hot?",
        "voice": "en-US-ChristopherNeural",
        "music": "epic",
        "topic": "Why is the Sun hot?",
        "scenes": [
            ("The Sun is not on fire. Its own gravity squeezes hydrogen so hard that atoms join "
             "together.",
             "the glowing Sun seen from space, its surface boiling with bright orange plasma and "
             "huge solar flares arcing slowly from its edge, the camera slowly pushes in."),
            ("This is called nuclear fusion, and it heats the core to about fifteen million "
             "degrees Celsius.",
             "glowing particles collide and fuse deep inside the blazing core of the Sun, bursts of "
             "white-hot energy flashing outward, the camera slowly moves through the swirling "
             "plasma."),
            ("That energy slowly travels outward, until it reaches us as the warm sunlight on your "
             "face.",
             "warm golden sunlight streams across a green valley at sunrise, glowing mist over the "
             "hills and trees, the camera slowly glides forward."),
        ],
    },
    {
        "name": "messi-or-ronaldo",
        "title": "Messi or Ronaldo?",
        "voice": "en-US-AndrewNeural",
        "music": "upbeat",
        "topic": "Is the Messi or Ronaldo debate over?",
        "scenes": [
            ("Messi or Ronaldo? Football fans have argued about it for nearly two decades.",
             "a huge football stadium at night packed with cheering fans waving scarves, bright "
             "floodlights and camera flashes, the camera sweeps slowly over the crowd."),
            ("Messi lifted the World Cup in 2022, and has won eight Ballon d'Or awards.",
             "a shining golden football trophy on a pedestal in a floodlit stadium, golden confetti "
             "falling slowly around it, the camera slowly circles the trophy."),
            ("Ronaldo has scored more international goals than any other man in history.",
             "a white soccer ball flies into the back of the net and the net ripples, seen from "
             "behind the goal under bright stadium floodlights, slow motion."),
            ("So is the debate over? Numbers cannot settle it. Every fan decides for themselves.",
             "football fans seen from behind, half in light blue shirts and half in red shirts, "
             "raising their arms toward a glowing stadium at night, the camera slowly rises."),
        ],
    },
    {
        "name": "india-wins-the-world-cup",
        "title": "India wins the World Cup",
        "voice": "en-IN-PrabhatNeural",
        "music": "epic",
        "topic": "India winning the 2026 Men's T20 World Cup",
        "scenes": [
            ("On the eighth of March 2026, cricket fans across India were watching one match.",
             "cricket fans seen from behind watching a giant glowing screen in a crowded city "
             "street at night, the camera slowly pushes in."),
            ("In the World Cup final at Ahmedabad, India beat New Zealand by ninety six runs.",
             "a packed cricket stadium at night seen from high in the stands, the green pitch "
             "glowing under bright floodlights, the camera slowly sweeps across the stadium."),
            ("They became the first team to win the men's T20 World Cup twice in a row.",
             "a golden cricket trophy standing on the green grass of a floodlit stadium, blue "
             "confetti falling slowly around it, the camera slowly circles."),
            ("From small towns to big cities, a whole country celebrated together.",
             "golden fireworks bursting over a city skyline at night as huge crowds seen from "
             "behind celebrate in the streets, the camera slowly rises."),
        ],
    },
]


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    DONE.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8765", "--log-level", "warning"],
        cwd=BACKEND,
    )
    try:
        wait_for_server()
        for video in VIDEOS:
            if (DONE / f"{video['name']}.mp4").exists():
                print(f"{video['name']}: already done")
                continue
            if not make(video):
                print("Free video time is used up for today. Run again tomorrow to continue.")
                break
    finally:
        server.terminate()
        server.wait(30)


def wait_for_server() -> None:
    for _ in range(60):
        try:
            requests.get(f"{API}/health", timeout=2)
            return
        except requests.RequestException:
            time.sleep(1)
    raise SystemExit("The app did not start.")


def make(video: dict) -> bool:
    """Make one video. Returns False if free video time ran out before every scene had a clip."""
    scenes = [
        Scene(scene_number=n, narration=text, visual_prompt=STYLE + prompt, image_seed=n)
        for n, (text, prompt) in enumerate(video["scenes"], start=1)
    ]
    project = requests.post(f"{API}/projects", json={
        "topic": video["topic"],
        "scene_count": len(scenes),
        "voice_id": video["voice"],
        "visual_mode": "video_best",
        "music": video["music"],
        "title": video["title"],
    }).json()
    url = f"{API}/projects/{project['id']}"
    while (project := requests.get(url).json())["busy"] and project["stage"] == "script":
        time.sleep(1)
    if not project["scenes"]:
        print(f"{video['name']}: the script failed: {project['error']}")
        return False

    # Bring back clips and start pictures made on earlier days, then set our own scenes.
    folder = settings.visuals_dir / project["id"]
    folder.mkdir(parents=True, exist_ok=True)
    for scene in scenes:
        clip = image_path(project["id"], scene, scene.image_seed, VisualMode.VIDEO_BEST)
        start = image_path(project["id"], scene, scene.image_seed, VisualMode.IMAGES)
        start = start.with_name(f"{start.stem}_start.jpg")
        for path in (clip, start):
            if (CACHE / path.name).exists():
                shutil.copyfile(CACHE / path.name, path)
    for scene in scenes:
        edit = {"narration": scene.narration, "visual_prompt": scene.visual_prompt}
        requests.patch(f"{url}/scenes/{scene.scene_number}", json=edit).raise_for_status()

    while (project := requests.get(url).json())["busy"]:
        time.sleep(3)
    for path in folder.glob("*"):
        if path.suffix == ".mp4" or path.name.endswith("_start.jpg"):
            shutil.copyfile(path, CACHE / path.name)

    has_clip = [scene["image_url"].endswith(".mp4") for scene in project["scenes"]]
    print(f"{video['name']}: {sum(has_clip)} of {len(has_clip)} scenes have clips")
    if not all(has_clip):
        return False

    requests.post(f"{url}/render")
    time.sleep(1)
    while (project := requests.get(url).json())["busy"]:
        time.sleep(2)
    if not project["video_url"]:
        print(f"{video['name']}: rendering failed: {project['error']}")
        return False
    (DONE / f"{video['name']}.mp4").write_bytes(requests.get(f"{url}/video").content)
    (DONE / f"{video['name']}.json").write_text(json.dumps(project, indent=2))
    print(f"{video['name']}: done")
    return True


if __name__ == "__main__":
    main()
