import { samples } from '../gallery.js'

export default function Gallery() {
  return (
    <section aria-labelledby="gallery-title" className="mt-20">
      <h2 id="gallery-title" className="text-2xl font-bold">
        Sample Gallery
      </h2>
      {samples.length === 0 ? (
        <p className="mt-2 text-soft">Videos made with this app will appear here.</p>
      ) : (
        <ul className="mt-6 grid gap-6 md:grid-cols-2 xl:grid-cols-4">
          {samples.map((sample) => (
            <li key={sample.video}>
              <video
                controls
                playsInline
                preload="none"
                poster={sample.poster}
                src={sample.video}
                aria-label={sample.title}
                className="aspect-video w-full rounded-xl bg-black"
              />
              <h3 className="mt-3 text-lg font-bold">{sample.title}</h3>
              <p className="text-soft">{sample.description}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
