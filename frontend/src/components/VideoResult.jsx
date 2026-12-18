import { useEffect, useRef } from 'react'
import { downloadUrl } from '../api.js'

export default function VideoResult({ project }) {
  const section = useRef(null)

  useEffect(() => {
    section.current.scrollIntoView({ block: 'start' })
  }, [project.video_url])

  return (
    <section ref={section} aria-labelledby="video-title" className="scroll-mt-6 space-y-4 lg:scroll-mt-36">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="video-title" className="text-2xl font-bold">
          Your video is ready
        </h2>
        <a href={downloadUrl(project.id)} className="button-primary">
          Download MP4
        </a>
      </div>
      <video
        key={project.video_url}
        controls
        playsInline
        src={project.video_url}
        className={
          project.shape === 'portrait'
            ? 'mx-auto aspect-[9/16] max-h-[80vh] rounded-2xl bg-black'
            : 'aspect-video w-full rounded-2xl bg-black'
        }
      />
    </section>
  )
}
