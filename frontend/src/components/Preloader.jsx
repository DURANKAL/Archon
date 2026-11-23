import { useState } from 'react'

const reduced = () =>
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

export default function Preloader() {
  const [done, setDone] = useState(reduced)
  if (done) return null
  return (
    <div
      className="pre"
      aria-hidden="true"
      onAnimationEnd={(e) => e.target === e.currentTarget && setDone(true)}
    >
      <div className="pre-word">
        {'Archon'.split('').map((c, i) => (
          <span key={i} style={{ '--i': i }}>{c}</span>
        ))}
      </div>
    </div>
  )
}
