/** Shows a scene's picture, or plays its video clip on a silent loop. */
export default function Visual({ url, description, className, small = false }) {
  if (url.endsWith('.mp4')) {
    return (
      <video
        src={url}
        aria-label={description}
        muted
        loop
        playsInline
        autoPlay={!small}
        preload={small ? 'metadata' : 'auto'}
        className={className}
      />
    )
  }
  return <img src={url} alt={description ?? ''} className={className} />
}
