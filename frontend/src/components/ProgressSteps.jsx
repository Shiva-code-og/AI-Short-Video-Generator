const STEPS = [
  { stage: 'script', label: 'Generating Script' },
  { stage: 'assets', label: 'Generating Visuals & Voiceover' },
  { stage: 'render', label: 'Rendering MP4' },
]

function stepState(project, stage) {
  const { scenes, video_url: videoUrl } = project
  const current = project.stage === stage
  if (current && project.error) return 'failed'
  if (current && project.busy) return 'active'

  const done = {
    script: scenes.length > 0,
    assets: scenes.length > 0 && scenes.every((scene) => scene.audio_url && scene.image_url),
    render: Boolean(videoUrl),
  }
  return done[stage] ? 'done' : 'waiting'
}

function detail(project, stage) {
  const { scenes } = project
  if (stage === 'script') return 'Writing your scenes'
  if (stage === 'render') return `${project.render_percent}% rendered`
  const voices = scenes.filter((scene) => scene.audio_url).length
  const pictures = scenes.filter((scene) => scene.image_url).length
  return `${voices} of ${scenes.length} voices, ${pictures} of ${scenes.length} pictures`
}

const MARKS = { done: '✓', failed: '!' }
const STATE_NAMES = { done: 'done', failed: 'failed', active: 'in progress', waiting: 'waiting' }
const CIRCLE = {
  done: 'bg-lamp text-lamp-ink',
  active: 'border-2 border-lamp text-lamp animate-pulse',
  failed: 'bg-alert text-ground',
  waiting: 'border-2 border-line text-soft',
}

export default function ProgressSteps({ project }) {
  return (
    <ol aria-live="polite" className="grid gap-4 rounded-2xl bg-panel p-5 sm:grid-cols-3">
      {STEPS.map(({ stage, label }, index) => {
        const state = stepState(project, stage)
        return (
          <li key={stage} className="flex gap-3">
            <span
              aria-hidden="true"
              className={`grid size-7 shrink-0 place-items-center rounded-full text-sm font-bold ${CIRCLE[state]}`}
            >
              {MARKS[state] ?? index + 1}
            </span>
            <div className="min-w-0">
              <p className={state === 'waiting' ? 'text-soft' : 'font-semibold'}>
                {label}
                <span className="sr-only">: {STATE_NAMES[state]}</span>
              </p>
              {state === 'active' && (
                <p className="text-sm text-soft tabular-nums">{detail(project, stage)}</p>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
