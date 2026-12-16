import { useState } from 'react'

const SCENE_COUNTS = [3, 4, 5]

export default function TopicForm({ voices, busy, onSubmit }) {
  const [topic, setTopic] = useState('')
  const [sceneCount, setSceneCount] = useState(3)
  const [voiceId, setVoiceId] = useState('')
  const [sending, setSending] = useState(false)

  const ready = topic.trim().length >= 3 && voices.length > 0

  async function submit(event) {
    event.preventDefault()
    setSending(true)
    await onSubmit({
      topic: topic.trim(),
      scene_count: sceneCount,
      voice_id: voiceId || voices[0].id,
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

      <button type="submit" disabled={!ready || busy || sending} className="button-primary w-full">
        Generate storyboard
      </button>
    </form>
  )
}
