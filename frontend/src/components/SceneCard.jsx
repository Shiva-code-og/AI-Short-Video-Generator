import { useEffect, useState } from 'react'
import Visual from './Visual.jsx'

/** A text box that saves when the user leaves it. */
function EditableText({ id, label, value, rows, disabled, onSave }) {
  const [draft, setDraft] = useState(value)

  useEffect(() => setDraft(value), [value])

  function save() {
    const text = draft.trim()
    if (!text) setDraft(value)
    else if (text !== value) onSave(text)
  }

  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold text-soft">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        maxLength={1000}
        value={draft}
        disabled={disabled}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={save}
        className="field resize-y"
      />
    </div>
  )
}

/** Every picture or clip made for this prompt. Click one to use it in the video. */
function PictureChoices({ scene, noun, locked, onChoose }) {
  if (scene.picture_options.length < 2) return null
  return (
    <fieldset className="mt-3">
      <legend className="mb-1.5 text-sm text-soft">Your {noun}s so far: choose one</legend>
      <div className="flex flex-wrap gap-2">
        {scene.picture_options.map((option, index) => {
          const chosen = option.seed === scene.image_seed
          return (
            <button
              key={option.seed}
              type="button"
              disabled={locked || chosen}
              aria-pressed={chosen}
              aria-label={`Use ${noun} ${index + 1}`}
              onClick={() => onChoose(option.seed)}
              className={`w-20 overflow-hidden rounded-md border-2 disabled:cursor-default ${chosen ? 'border-lamp' : 'border-transparent opacity-70 hover:opacity-100'}`}
            >
              <Visual url={option.url} small className="aspect-video w-full object-cover" />
            </button>
          )
        })}
      </div>
    </fieldset>
  )
}

export default function SceneCard({
  scene,
  video,
  portrait,
  creating,
  locked,
  onSave,
  onNewPicture,
}) {
  const number = scene.scene_number
  const frame = portrait ? 'mx-auto aspect-[9/16] max-h-80' : 'aspect-video w-full'
  const noun = video ? 'clip' : 'picture'

  return (
    <li
      id={`scene-${number}`}
      className="grid scroll-mt-6 gap-5 lg:scroll-mt-36 rounded-2xl bg-panel p-5 md:grid-cols-[2fr_3fr]"
    >
      <div>
        <h3 className="mb-3 text-lg font-bold">Scene {number}</h3>
        {scene.image_url ? (
          <Visual
            key={scene.image_url}
            url={scene.image_url}
            description={scene.visual_prompt}
            className={`${frame} rounded-lg object-cover`}
          />
        ) : (
          <div
            className={`grid ${frame} place-items-center rounded-lg bg-field text-soft ${creating ? 'animate-pulse' : ''}`}
          >
            {creating ? `Waiting for ${noun}` : `New ${noun} needed`}
          </div>
        )}
        <button
          type="button"
          onClick={onNewPicture}
          disabled={locked || !scene.image_url}
          className="mt-3 text-sm font-semibold text-lamp underline-offset-4 hover:underline disabled:text-soft disabled:no-underline"
        >
          Try another {noun}
        </button>
        <PictureChoices
          scene={scene}
          noun={noun}
          locked={locked}
          onChoose={(seed) => onSave({ image_seed: seed })}
        />
        {scene.audio_url ? (
          <audio
            controls
            src={scene.audio_url}
            aria-label={`Voiceover for scene ${number}`}
            className="mt-3 h-10 w-full"
          />
        ) : (
          <p className="mt-3 flex h-10 items-center text-sm text-soft">
            {creating ? 'Waiting for voiceover' : 'New voiceover needed'}
          </p>
        )}
      </div>

      <div className="space-y-4">
        <EditableText
          id={`narration-${number}`}
          label="Narration"
          value={scene.narration}
          rows={3}
          disabled={locked}
          onSave={(narration) => onSave({ narration })}
        />
        <EditableText
          id={`visual-${number}`}
          label="Visual prompt"
          value={scene.visual_prompt}
          rows={4}
          disabled={locked}
          onSave={(visual_prompt) => onSave({ visual_prompt })}
        />
      </div>
    </li>
  )
}
