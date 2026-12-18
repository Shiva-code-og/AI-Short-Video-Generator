# Architecture

The app turns a topic into a narrated MP4. The user reviews and edits the storyboard before the video is rendered.

## Overview

```mermaid
flowchart LR
    UI["React + Vite + Tailwind"] -->|REST, polling| API["FastAPI"]
    API --> S["Storyboard service"] --> G["Gemini API"]
    API --> V["Voiceover service"] --> E["edge-tts"]
    API --> K["Clips service"] --> L["LTX-Video on Hugging Face"]
    API --> I["Visuals service"] --> P["Pollinations.ai"]
    API --> C["Video compiler"] --> M["MoviePy + FFmpeg"]
    V & I --> D[("media folder")]
    D --> C --> D
```

The browser only talks to FastAPI. The Gemini key stays in `backend/.env`.

## User flow

1. **Generating Script:** Gemini returns a JSON list of scenes, each with `scene_number`, `narration` and `visual_prompt`.
2. **Generating Visuals & Voiceover:** each scene gets an image and an MP3.
3. **Review:** the user sees every scene and can edit its narration or visual prompt.
4. **Rendering MP4:** assets for edited scenes are regenerated, then the video is compiled.
5. **Result:** the MP4 plays in the browser and can be downloaded.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Check that the key and FFmpeg are set up |
| GET | `/api/voices` | List narrator voices |
| POST | `/api/projects` | Start a project from topic, scene count and voice |
| GET | `/api/projects/{id}` | Get progress, scenes and errors |
| PATCH | `/api/projects/{id}/scenes/{n}` | Edit a scene |
| POST | `/api/projects/{id}/scenes/{n}/new-picture` | Make another picture from the same prompt |
| POST | `/api/projects/{id}/assets` | Create files for edited scenes, or retry after an error |
| POST | `/api/projects/{id}/render` | Render the MP4 |
| GET | `/api/projects/{id}/video` | Download the MP4 |
| GET | `/media/...` | Play generated audio, images and video |

A project is in one of four stages: `script`, `assets`, `review` or `render`. If a step fails, the project stays in that stage with an error message, so the user can see what failed and try again.

## Design decisions

| Decision | Reason |
|---|---|
| Work runs in background jobs and the UI polls for progress | Generation takes longer than a normal web request should |
| Projects are kept in memory | Simple, and enough for one server. A restart forgets projects, so a production version would use a database |
| Scenes can be edited while images load | Images are the slowest step, so the user does not have to wait to start editing |
| Narration has a word budget based on scene count | Keeps videos within 15–30 seconds |
| File names include a hash of the text they were made from | Only edited parts are regenerated, and a failed run continues where it stopped |
| Each scene stores an image seed, and picture file names include it | A new seed gives a new picture, and earlier pictures stay on disk so the user can switch back |
| Images are requested one at a time, waiting as long as the service asks | Pollinations allows one free image every 45 seconds per network |
| Voiceovers are made in parallel | edge-tts has no such limit, so all scenes finish in seconds |
| Transitions blend in the previous scene's last frame | Each scene stays exactly as long as its audio, and voices never overlap |
| Captions use the word times that edge-tts sends with the audio | Each phrase appears exactly when it is spoken, with no extra speech recognition |
| Video clips come from a free Hugging Face demo | Real motion at no cost. Paid video APIs and Gemini's video models are not on free plans |
| In video mode, voices are made before clips | Each clip is requested at its voiceover's length, then the video step fits it exactly |
| Still images get a slow zoom | Adds movement, so the result feels like a video and not a slideshow |
| Visuals come from Pollinations, not Pexels | Pexels has paused new API keys (checked December 2026) |
| Gemini models are a configurable list | `gemini-2.5-flash` was retired on 1 December 2026, and Google routes its requests to `gemini-3.5-flash-lite`. A different model, `gemini-3.6-flash`, is the backup when that one is busy |
| Busy models are retried with growing waits | Free models often reply "high demand" for a few seconds |
| Storyboards with repeated visual prompts are rejected | The same prompt gives the same picture |
| The video encoder uses two threads and a fast preset | Keeps memory near 270 MB, so a video can render on a free 512 MB server |
| In production, Vercel passes `/api` and `/media` to Render | The browser uses one address, so no cross-origin setup is needed |
| Network calls have timeouts and retries | A failed request gives a clear error before rendering starts |

## Output

1280×720, 24 FPS, H.264 video, AAC audio.

## Folder structure

```
backend/
  app/
    main.py            API entry point
    config.py          settings from .env
    api.py             web routes
    models.py          data shapes
    services/          storyboard, voiceover, captions, visuals, assets, compiler, projects
  tests/
  media/               generated files, not committed
frontend/
  src/
    App.jsx            page layout
    useProject.js      current project, saving and progress polling
    api.js             all requests to the backend
    components/        form, progress, storyboard, video, gallery
  public/              static files
docs/
```

## Build phases

1. Foundation: structure, settings, health check
2. Storyboard generator (Gemini)
3. Voiceover and visuals (edge-tts, Pollinations)
4. Video compiler (MoviePy, FFmpeg)
5. API and background jobs
6. React studio interface
7. End-to-end testing, sample gallery, README and demo
