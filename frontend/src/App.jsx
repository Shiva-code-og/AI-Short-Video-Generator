import { useEffect, useRef, useState } from 'react'
import { getHealth, getVoices } from './api.js'
import Gallery from './components/Gallery.jsx'
import ProgressSteps from './components/ProgressSteps.jsx'
import Storyboard from './components/Storyboard.jsx'
import TopicForm from './components/TopicForm.jsx'
import VideoResult from './components/VideoResult.jsx'
import { useProject } from './useProject.js'

function setupProblem(health) {
  if (!health.gemini_key_configured) return 'Add GEMINI_API_KEY to backend/.env, then restart the backend.'
  if (!health.ffmpeg_available) return 'FFmpeg was not found. Install it, then restart the backend.'
  return null
}

function Notice({ message, action }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-alert/50 bg-panel p-5"
    >
      <p className="text-alert">{message}</p>
      {action && (
        <button type="button" onClick={action} className="button-secondary">
          Try again
        </button>
      )}
    </div>
  )
}

function EmptyStage() {
  return (
    <div className="grid min-h-80 place-items-center rounded-2xl border border-dashed border-line p-8 text-center">
      <div className="max-w-sm">
        <h2 className="text-2xl font-bold">Your storyboard will appear here</h2>
        <p className="mt-2 text-soft">
          Enter a topic to get a script, pictures and a voiceover. You can change every scene before
          the video is made.
        </p>
      </div>
    </div>
  )
}

export default function App() {
  const [voices, setVoices] = useState([])
  const [startupError, setStartupError] = useState(null)
  const [waking, setWaking] = useState(false)
  const status = useRef(null)
  const {
    project,
    requestError,
    create,
    saveScene,
    newPicture,
    uploadClip,
    removeClip,
    updateAssets,
    render,
  } = useProject()

  useEffect(() => {
    // A free server sleeps when nobody uses it, so explain a slow first reply.
    const timer = setTimeout(() => setWaking(true), 3000)
    Promise.all([getVoices(), getHealth()])
      .then(
        ([voiceList, health]) => {
          setVoices(voiceList)
          setStartupError(setupProblem(health))
        },
        (error) => setStartupError(error.message),
      )
      .finally(() => {
        clearTimeout(timer)
        setWaking(false)
      })
    return () => clearTimeout(timer)
  }, [])

  // The buttons are below the storyboard, so bring the progress back into view.
  function showStatus(action) {
    status.current.scrollIntoView({ block: 'start' })
    return action()
  }

  const retry = {
    script: () =>
      create({
        topic: project.topic,
        scene_count: project.scene_count,
        voice_id: project.voice_id,
      }),
    assets: updateAssets,
    render,
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <header className="mb-8">
        <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
          AI Short-Video Studio
        </h1>
        <p className="mt-2 text-lg text-soft">Turn a topic into a short narrated video.</p>
      </header>

      <main>
        <div className="grid items-start gap-6 lg:grid-cols-[21rem_minmax(0,1fr)] lg:gap-8">
          <div className="lg:sticky lg:top-6">
            <TopicForm voices={voices} busy={project?.busy ?? false} onSubmit={create} />
          </div>

          <div className="min-w-0 space-y-6">
            {waking && (
              <p role="status" className="rounded-2xl bg-panel p-5">
                Starting the server. This can take about a minute.
              </p>
            )}
            {startupError && <Notice message={startupError} />}
            {requestError && requestError !== startupError && <Notice message={requestError} />}

            {project ? (
              <>
                {/* On large screens this stays in view, so progress and errors are never missed. */}
                <div ref={status} className="z-10 scroll-mt-4 space-y-3 bg-ground lg:sticky lg:top-0 lg:py-4">
                  <ProgressSteps project={project} />
                  {project.error && (
                    <Notice message={project.error} action={retry[project.stage]} />
                  )}
                </div>
                {project.video_url && <VideoResult project={project} />}
                {project.scenes.length > 0 && (
                  <Storyboard
                    key={project.id}
                    project={project}
                    onSaveScene={saveScene}
                    onNewPicture={newPicture}
                    onUploadClip={uploadClip}
                    onRemoveClip={removeClip}
                    onUpdateAssets={() => showStatus(updateAssets)}
                    onRender={() => showStatus(render)}
                  />
                )}
              </>
            ) : (
              <EmptyStage />
            )}
          </div>
        </div>

        <Gallery />
      </main>

      <footer className="mt-16 border-t border-line pt-6 text-sm text-soft">
        Scripts by Google Gemini. Pictures by{' '}
        <a href="https://pollinations.ai" className="underline">
          Pollinations.ai
        </a>
        . Video clips by{' '}
        <a href="https://huggingface.co/spaces/Lightricks/ltx-video-distilled" className="underline">
          LTX-Video
        </a>{' '}
        on Hugging Face. Voices by edge-tts.
      </footer>
    </div>
  )
}
