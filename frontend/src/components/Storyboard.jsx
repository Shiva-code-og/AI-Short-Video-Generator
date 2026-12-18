import SceneCard from './SceneCard.jsx'
import Timeline from './Timeline.jsx'

// The voices speak 2.2 to 3.1 words per second.
const WORDS_PER_SECOND = 2.6

function estimateSeconds(scenes) {
  const words = scenes.flatMap((scene) => scene.narration.trim().split(/\s+/)).length
  return Math.round(words / WORDS_PER_SECOND)
}

export default function Storyboard({
  project,
  onSaveScene,
  onNewPicture,
  onUploadClip,
  onRemoveClip,
  onUpdateAssets,
  onRender,
}) {
  const { scenes, busy, stage } = project
  const creating = busy && stage === 'assets'
  const video = project.visual_mode !== 'images'
  const noun = video ? 'clip' : 'picture'
  const locked = busy && stage === 'render'
  const complete = scenes.every((scene) => scene.audio_url && scene.image_url)

  return (
    <section aria-labelledby="storyboard-title" className="space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="storyboard-title" className="text-2xl font-bold">
          Storyboard
        </h2>
        {!project.video_url && (
          <p className="text-soft tabular-nums">About {estimateSeconds(scenes)} seconds long</p>
        )}
      </div>

      <Timeline scenes={scenes} />

      <p className="max-w-prose text-soft">
        {creating
          ? video
            ? 'Voices come first, then each clip is made on a free shared GPU, usually in about a minute. You can edit the scenes while you wait.'
            : 'Free pictures arrive one at a time and can take a minute or more each. You can edit the scenes while you wait.'
          : `Edit any text below. It saves when you click away, and only the parts you changed are made again. Not happy with a ${noun}? Try another one.`}
      </p>

      <ul className="space-y-4">
        {scenes.map((scene) => (
          <SceneCard
            key={scene.scene_number}
            scene={scene}
            video={video}
            portrait={project.shape === 'portrait'}
            creating={creating}
            locked={locked}
            onSave={(changes) => onSaveScene(scene.scene_number, changes)}
            onNewPicture={() => onNewPicture(scene.scene_number)}
            onUploadClip={(file) => onUploadClip(scene.scene_number, file)}
            onRemoveClip={() => onRemoveClip(scene.scene_number)}
          />
        ))}
      </ul>

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={onRender}
          disabled={busy || Boolean(project.video_url)}
          className="button-primary"
        >
          {project.video_url ? 'Video is up to date' : 'Render video'}
        </button>
        {!complete && !busy && (
          <button type="button" onClick={onUpdateAssets} className="button-secondary">
            Preview changes first
          </button>
        )}
      </div>
    </section>
  )
}
