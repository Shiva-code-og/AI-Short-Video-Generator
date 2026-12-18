import { useEffect, useRef, useState } from 'react'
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

/** Lets the user bring in a clip made elsewhere, such as Google Flow (Veo). */
function YourOwnClip({ scene, portrait, locked, onUpload, onRemove }) {
  const [copied, setCopied] = useState(false)
  const [uploading, setUploading] = useState(false)
  const input = useRef(null)

  async function copyPrompt() {
    const shape = portrait ? 'Vertical 9:16' : 'Landscape 16:9'
    const prompt = `${scene.visual_prompt} ${shape}. No on-screen text or subtitles. No music; natural sound effects only.`
    await navigator.clipboard.writeText(prompt)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  async function upload(event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    setUploading(true)
    await onUpload(file)
    setUploading(false)
  }

  return (
    <div className="mt-3 rounded-lg border border-line p-3">
      <p className="text-sm font-semibold">Your own clip (optional)</p>
      <p className="mt-0.5 text-sm text-soft">
        For the best quality, make this scene in Google Flow (Veo) and upload it here.
      </p>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2 text-sm font-semibold">
        <button type="button" onClick={copyPrompt} className="text-lamp underline-offset-4 hover:underline">
          {copied ? 'Copied' : 'Copy prompt for Google Flow'}
        </button>
        {scene.uploaded_clip ? (
          <button
            type="button"
            onClick={onRemove}
            disabled={locked}
            className="text-lamp underline-offset-4 hover:underline disabled:text-soft"
          >
            Remove your clip
          </button>
        ) : (
          <>
            <button
              type="button"
              onClick={() => input.current.click()}
              disabled={locked || uploading}
              className="text-lamp underline-offset-4 hover:underline disabled:text-soft disabled:no-underline"
            >
              {uploading ? 'Uploading…' : 'Upload your own clip (MP4)'}
            </button>
            <input
              ref={input}
              type="file"
              accept="video/mp4"
              onChange={upload}
              className="hidden"
              aria-label={`Upload a clip for scene ${scene.scene_number}`}
            />
          </>
        )}
      </div>
    </div>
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
  onUploadClip,
  onRemoveClip,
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
        <div className="mb-3 flex items-center gap-2">
          <h3 className="text-lg font-bold">Scene {number}</h3>
          {scene.uploaded_clip && (
            <span className="rounded bg-lamp px-1.5 text-sm font-semibold text-lamp-ink">Your clip</span>
          )}
        </div>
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
        {!scene.uploaded_clip && (
        <button
          type="button"
          onClick={onNewPicture}
          disabled={locked || !scene.image_url}
          className="mt-3 text-sm font-semibold text-lamp underline-offset-4 hover:underline disabled:text-soft disabled:no-underline"
        >
          Try another {noun}
        </button>
        )}
        {!scene.uploaded_clip && (
          <PictureChoices
            scene={scene}
            noun={noun}
            locked={locked}
            onChoose={(seed) => onSave({ image_seed: seed })}
          />
        )}
        {video && (
          <YourOwnClip
            scene={scene}
            portrait={portrait}
            locked={locked}
            onUpload={onUploadClip}
            onRemove={onRemoveClip}
          />
        )}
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
