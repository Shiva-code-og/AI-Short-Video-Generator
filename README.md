# AI Short-Video Studio

Turn a topic into a short narrated MP4. Enter an idea, review and edit the storyboard, then render and download the video.

**[Open the live app](https://ai-short-video-generator-ashy.vercel.app/)**. It runs on free servers, so the first visit can take a minute to start and a new video takes several minutes. The Sample Gallery plays straight away.

![The studio with a finished video](docs/screenshot.png)

## Features

- Writes a 3 to 5 scene script with Google Gemini
- Creates a picture for each scene with Pollinations.ai, with no key needed
- Narrates each scene with a choice of six edge-tts voices
- Lets you edit any scene while pictures are still loading, and remakes only what changed
- Renders a 1280×720, 24 FPS H.264/AAC video with a slow zoom and smooth transitions
- Shows live progress, with clear errors and a retry button
- Plays the video in the browser, with one-click download

## Sample videos

Three videos made with this app are in [`frontend/public/gallery`](frontend/public/gallery). They also appear in the app's Sample Gallery.

## Tech stack

| Part | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS |
| Backend | Python, FastAPI, Uvicorn |
| Script | Google Gemini API |
| Pictures | Pollinations.ai |
| Voiceover | edge-tts |
| Video | MoviePy, FFmpeg |

## Setup

You need Python 3.11 or newer, Node.js 22 or newer, and [FFmpeg](https://ffmpeg.org/download.html). Check that `ffmpeg -version` works in your terminal.

### 1. Backend

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

```bash
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS or Linux
```

Install the packages:

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env`, then add a free Gemini key from [Google AI Studio](https://aistudio.google.com/apikey):

```
GEMINI_API_KEY=your_key_here
```

Start the server:

```bash
uvicorn app.main:app
```

### 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Run the tests

```bash
cd backend
pytest
```

The tests use stand-ins for the online services, so they need no API key. FFmpeg is needed because one test renders a real video.

## Deploy

The backend runs on [Render](https://render.com) and the frontend on [Vercel](https://vercel.com). Both have free plans.

1. **Render:** choose **New > Blueprint** and connect this repository. Render reads `render.yaml` and asks for `GEMINI_API_KEY`.
2. **Vercel:** import this repository and set **Root Directory** to `frontend`. `frontend/vercel.json` passes `/api` and `/media` requests to the backend, so its address must match your Render service.

On the free plan the backend sleeps after 15 minutes without visitors and takes about a minute to wake. Rendering takes a few minutes because the free server is small. Generated videos are deleted when it restarts, so download the ones you want to keep.

## How it works

1. **Generating Script:** Gemini returns a JSON list of scenes, which is checked before use.
2. **Generating Visuals & Voiceover:** voiceovers are made together. Pictures are made one at a time.
3. **Review:** edit the narration or visual prompt of any scene.
4. **Rendering MP4:** each picture lasts exactly as long as its voiceover.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the API and the reasons behind the main decisions.

## Known limits

- **Pictures are slow.** Pollinations allows one free picture every 45 seconds per network, so a video takes a few minutes. The app waits and retries by itself.
- **Free pictures have a small watermark,** and the free model draws some subjects poorly, such as close-ups of insects.
- **Gemini can get facts wrong.** Review the narration before you share a video.
- **Projects are kept in memory.** Restarting the backend forgets them. A production version would use a database.

## A note on the Gemini model

The app asks for `gemini-2.5-flash`. Google retired that model on 1 December 2026 and sends its requests to `gemini-3.5-flash-lite`. If it is busy, the app tries `gemini-3.6-flash`. You can change the list with `GEMINI_MODELS` in `.env`.
