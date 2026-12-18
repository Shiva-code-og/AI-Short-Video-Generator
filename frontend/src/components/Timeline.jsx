import Visual from './Visual.jsx'

/** A strip like the one in a video editor. Wider scenes have more words to speak. */
export default function Timeline({ scenes }) {
  return (
    <nav aria-label="Scenes" className="flex h-16 gap-1 overflow-hidden rounded-xl">
      {scenes.map((scene) => (
        <a
          key={scene.scene_number}
          href={`#scene-${scene.scene_number}`}
          aria-label={`Go to scene ${scene.scene_number}`}
          style={{ flexGrow: scene.narration.split(/\s+/).length }}
          className="relative min-w-0 basis-0 bg-field -outline-offset-2"
        >
          {scene.image_url && (
            <Visual url={scene.image_url} small className="size-full object-cover opacity-75" />
          )}
          <span className="absolute bottom-1.5 left-1.5 rounded bg-ground/85 px-1.5 text-sm font-semibold">
            {scene.scene_number}
          </span>
        </a>
      ))}
    </nav>
  )
}
