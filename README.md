# AI Short-Video Studio

**Type a topic and get a short narrated video with captions.**

The app writes the script, makes a short AI video clip (or picture) for each scene, records the voice and puts everything together as an MP4. You can review and change every scene before the video is made.

**[Open the live app](https://ai-short-video-generator-ashy.vercel.app/)**

> The live app runs on free servers. The first visit can take a minute to start, and making a new video takes several minutes. The sample videos play straight away.

## Demo video

Click the picture to watch the full walkthrough (1 min 35 s): choosing the options, the storyboard Gemini writes, bringing in clips from Google Veo, rendering with captions and music, and playing the final MP4. Waiting time is cut and marked on screen.

[![Watch the demo video](frontend/public/demo/demo.jpg)](https://ai-short-video-generator-ashy.vercel.app/demo/demo.mp4)

You can also [download it from this repository](https://github.com/Shiva-code-og/AI-Short-Video-Generator/raw/main/frontend/public/demo/demo.mp4).

## Sample videos

Made with this app. The footage comes from Google Veo (through Google Flow); the script, voice, captions, music and editing come from this app. Click a picture to watch.

| Chandrayaan-3 | Why is the Sun hot? | Messi or Ronaldo? | India wins the World Cup |
|---|---|---|---|
| [![Chandrayaan-3](frontend/public/gallery/chandrayaan-3.jpg)](https://ai-short-video-generator-ashy.vercel.app/gallery/chandrayaan-3.mp4) | [![Why is the Sun hot?](frontend/public/gallery/why-is-the-sun-hot.jpg)](https://ai-short-video-generator-ashy.vercel.app/gallery/why-is-the-sun-hot.mp4) | [![Messi or Ronaldo?](frontend/public/gallery/messi-or-ronaldo.jpg)](https://ai-short-video-generator-ashy.vercel.app/gallery/messi-or-ronaldo.mp4) | [![India wins the World Cup](frontend/public/gallery/india-wins-the-world-cup.jpg)](https://ai-short-video-generator-ashy.vercel.app/gallery/india-wins-the-world-cup.mp4) |

## How to use it

1. Type a topic, then choose 3 to 5 scenes, the visuals (**best clips**, **fast clips** or **pictures**), a voice, the format, background music and an optional title.
2. Click **Generate storyboard**.
3. Read each scene. Change the narration or the picture description, or click **Try another picture**.
4. Click **Render video**.
5. Watch the video and click **Download MP4**.

## How it works

```mermaid
flowchart LR
    A["Your topic"] --> B["Script<br/>Google Gemini"]
    B --> C["Video clips<br/>LTX-Video on Hugging Face<br/>or pictures from Pollinations.ai"]
    B --> D["Voice and caption times<br/>edge-tts"]
    C --> E["You review and edit"]
    D --> E
    E --> F["Final MP4<br/>MoviePy + FFmpeg"]
```

| Step shown in the app | What happens |
|---|---|
| Generating Script | Gemini writes the scenes as structured JSON, and the app checks them |
| Generating Visuals & Voiceover | Each scene gets a picture and a voiceover |
| Rendering MP4 | Each picture stays on screen exactly as long as its voiceover, with captions and smooth transitions |

![The studio with a finished video](docs/screenshot.png)

## Features

- **Real motion for free:** each scene can be a short AI video clip. In **best** mode, a picture is brought to life by Wan 2.2; in **fast** mode, LTX-Video makes the clip straight from the text. Both run on Hugging Face's free GPUs, and each clip is fitted to the exact length of its voiceover.
- **Bring your own clips:** for top quality, copy a scene's prompt into Google Flow (Veo, free daily credits), then upload the clip. The app trims it to the voice and keeps its sound effects quietly underneath.
- **Landscape or vertical:** 16:9 for YouTube, or 9:16 for Reels, Shorts and TikTok.
- **Editable storyboard:** change any scene, even while pictures are still loading. Only the changed parts are made again.
- **Try another clip or picture:** not happy with one? Get a new version from the same description. Every version is kept, so you can click back to the best one.
- **Background music and sound:** choose Epic, Calm or Upbeat music, which plays quietly under the voice, with a soft whoosh at each scene change. The tracks are original, made by `backend/scripts/make_music.py`.
- **Title on screen:** an optional title fades in over the first scene.
- **Captions that follow the voice:** each word lights up the moment it is spoken, like captions on short-form video apps.
- **Six narrator voices:** four American and two Indian.
- **Live progress:** see which step is running. If something fails, you get a clear message and a **Try again** button.
- **Right length:** generated scripts are checked to fit 15 to 30 seconds. If you edit the text, the app shows the new estimated length.
- **Standard output:** 1280×720 or 720×1280, 24 FPS, H.264 video and AAC audio.
- **Safe API key:** the key stays on the backend and never reaches the browser.

## Built with

| Part | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS |
| Backend | Python, FastAPI, Uvicorn |
| Script | Google Gemini API |
| Video clips | Wan 2.2 and LTX-Video, through free Hugging Face demos and `gradio_client` |
| Pictures | Pollinations.ai |
| Voice | edge-tts |
| Video | MoviePy, FFmpeg, Pillow |

## Run it on your computer

### What you need

- Python 3.11 or newer
- Node.js 22 or newer
- [FFmpeg](https://ffmpeg.org/download.html). Run `ffmpeg -version` to check that it is installed.
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

### Step 1: Start the backend

On Windows:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

On macOS or Linux:

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Open `backend/.env` and add your key:

```
GEMINI_API_KEY=your_key_here
```

For more free video clips a day, also add a free Hugging Face token (type **Read**) from [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens):

```
HF_TOKEN=your_token_here
```

Start the server:

```powershell
.venv\Scripts\python -m uvicorn app.main:app     # Windows
.venv/bin/python -m uvicorn app.main:app         # macOS or Linux
```

### Step 2: Start the frontend

Open a second terminal in the project folder:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

If PowerShell blocks `npm`, use `npm.cmd` instead.

### Run the tests

In the `backend` folder:

```powershell
.venv\Scripts\python -m pytest     # Windows
.venv/bin/python -m pytest         # macOS or Linux
```

The tests need FFmpeg but no API key.

## Project structure

```
backend/
  app/
    api.py               web addresses the frontend calls
    models.py            shape of the data
    config.py            settings from .env
    services/
      storyboard.py      writes the script with Gemini
      clips.py           makes the video clips
      visuals.py         makes the pictures
      voiceover.py       makes the voice
      captions.py        times and draws the captions
      assets.py          makes every file a project needs
      compiler.py        builds the MP4
      projects.py        runs the steps and tracks progress
  tests/
frontend/
  src/                   React app
  public/gallery/        sample videos
  public/demo/           demo video
docs/ARCHITECTURE.md     API and design decisions
```

## Deploy

The backend runs on [Render](https://render.com) and the frontend on [Vercel](https://vercel.com). Both have free plans.

1. **Render:** choose **New > Blueprint** and connect this repository. Enter your `GEMINI_API_KEY` when asked. Add `HF_TOKEN` under **Environment** for more free video clips.
2. **Vercel:** put your Render address in `frontend/vercel.json`. Then import the repository and set **Root Directory** to `frontend`. No environment variables are needed.

## Known limits

- **Free video clips are limited.** Hugging Face gives a few minutes of free GPU time a day (more with a free `HF_TOKEN`), which is roughly one or two videos. When it runs out, the app makes a free picture for that scene instead, so the video still gets finished. **Try another clip** works again the next day.
- **AI video gets some details wrong,** such as flags, text and hands. Review every clip, and use **Try another clip** or reword the description.

- **Pictures are slow.** Pollinations allows one free picture every 45 seconds per network. The app waits and retries by itself.
- **Picture quality varies.** The free model is weak at hands, faces and small animals, and adds a small watermark. Editing the visual prompt usually helps.
- **Gemini can get facts wrong.** Read the narration before you share a video.
- **Projects are kept in memory.** Restarting the backend forgets them. A production version would use a database.
- **`gemini-2.5-flash` has been retired.** Google now sends its requests to `gemini-3.5-flash-lite`. The app also has `gemini-3.6-flash` as a backup. You can change the list with `GEMINI_MODELS` in `.env`.

## Credits

Video clips are made with [LTX-Video](https://huggingface.co/spaces/Lightricks/ltx-video-distilled) by Lightricks. Captions use the [Instrument Sans](https://github.com/Instrument/instrument-sans) font, under the SIL Open Font License.
