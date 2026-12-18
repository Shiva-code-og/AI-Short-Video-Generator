import { useState } from 'react'

const SCENE_COUNTS = [3, 4, 5]

const SHAPES = [
  { value: 'landscape', label: 'Landscape 16:9', detail: 'YouTube and websites' },
  { value: 'portrait', label: 'Vertical 9:16', detail: 'Reels, Shorts, TikTok' },
]

const MUSIC_STYLES = [
  { value: 'epic', label: 'Epic' },
  { value: 'calm', label: 'Calm' },
  { value: 'upbeat', label: 'Upbeat' },
  { value: 'none', label: 'No music' },
]

const VISUAL_MODES = [
  {
    value: 'video_best',
    label: 'Video clips: best',
    detail: 'A picture brought to life by Wan 2.2. About a minute a scene.',
  },
  { value: 'video', label: 'Video clips: fast', detail: 'Straight from text with LTX-Video.' },
  { value: 'images', label: 'Pictures', detail: 'Still images with a slow zoom.' },
]

export default function TopicForm({ voices, busy, onSubmit }) {
  const [topic, setTopic] = useState('')
  const [sceneCount, setSceneCount] = useState(3)
  const [voiceId, setVoiceId] = useState('')
  const [visualMode, setVisualMode] = useState('video_best')
  const [music, setMusic] = useState('epic')
  const [shape, setShape] = useState('landscape')
  const [title, setTitle] = useState('')
  const [sending, setSending] = useState(false)

  const ready = topic.trim().length >= 3 && voices.length > 0

  async function submit(event) {
    event.preventDefault()
    setSending(true)
    await onSubmit({
      topic: topic.trim(),
      scene_count: sceneCount,
      voice_id: voiceId || voices[0].id,
      visual_mode: visualMode,
      music,
      shape,
      title: title.trim(),
    })
    setSending(false)
  }

  return (
    <form onSubmit={submit} className="space-y-6 rounded-2xl bg-panel p-5 sm:p-6">
      <div>
        <label htmlFor="topic" className="mb-2 block font-semibold">
          What is your video about?
        </label>
        <textarea
          id="topic"
          rows={4}
          maxLength={500}
          value={topic}
          onChange={(event) => setTopic(event.target.value)}
          placeholder="A topic, a question or a story idea"
          className="field resize-y"
        />
      </div>

      <fieldset>
        <legend className="mb-2 font-semibold">Scenes</legend>
        <div className="grid grid-cols-3 gap-2">
          {SCENE_COUNTS.map((count) => (
            <label
              key={count}
              className="cursor-pointer rounded-lg border border-line bg-field py-2.5 text-center font-semibold has-checked:border-lamp has-checked:bg-lamp has-checked:text-lamp-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-lamp"
            >
              <input
                type="radio"
                name="scenes"
                value={count}
                checked={sceneCount === count}
                onChange={() => setSceneCount(count)}
                className="sr-only"
              />
              {count}
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend className="mb-2 font-semibold">Visuals</legend>
        <div className="space-y-2">
          {VISUAL_MODES.map((mode) => (
            <label
              key={mode.value}
              className="flex cursor-pointer gap-3 rounded-lg border border-line bg-field p-3 has-checked:border-lamp has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-lamp"
            >
              <input
                type="radio"
                name="visuals"
                value={mode.value}
                checked={visualMode === mode.value}
                onChange={() => setVisualMode(mode.value)}
                className="mt-1 accent-lamp"
              />
              <span>
                <span className="block font-semibold">{mode.label}</span>
                <span className="block text-sm text-soft">{mode.detail}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <div>
        <label htmlFor="voice" className="mb-2 block font-semibold">
          Narrator voice
        </label>
        <select
          id="voice"
          value={voiceId || voices[0]?.id || ''}
          onChange={(event) => setVoiceId(event.target.value)}
          disabled={voices.length === 0}
          className="field"
        >
          {voices.map((voice) => (
            <option key={voice.id} value={voice.id}>
              {voice.label}
            </option>
          ))}
        </select>
      </div>

      <fieldset>
        <legend className="mb-2 font-semibold">Format</legend>
        <div className="grid grid-cols-2 gap-2">
          {SHAPES.map((option) => (
            <label
              key={option.value}
              className="cursor-pointer rounded-lg border border-line bg-field p-3 has-checked:border-lamp has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-lamp"
            >
              <input
                type="radio"
                name="shape"
                value={option.value}
                checked={shape === option.value}
                onChange={() => setShape(option.value)}
                className="sr-only"
              />
              <span className="block font-semibold">{option.label}</span>
              <span className="block text-sm text-soft">{option.detail}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div>
        <label htmlFor="music" className="mb-2 block font-semibold">
          Background music
        </label>
        <select
          id="music"
          value={music}
          onChange={(event) => setMusic(event.target.value)}
          className="field"
        >
          {MUSIC_STYLES.map((style) => (
            <option key={style.value} value={style.value}>
              {style.label}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label htmlFor="title" className="mb-2 block font-semibold">
          Title on screen <span className="font-normal text-soft">(optional)</span>
        </label>
        <input
          id="title"
          type="text"
          maxLength={60}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Shown over the first scene"
          className="field"
        />
      </div>

      <button type="submit" disabled={!ready || busy || sending} className="button-primary w-full">
        Generate storyboard
      </button>
    </form>
  )
}
