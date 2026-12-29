import { useId } from 'react'

// Archon mark: a circle with an ascending "A", in ice blue. No box around it.
export default function ArchonMark({ size = 24, className = '' }) {
  const id = useId()
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="1" stopColor="#a9d6ff" />
        </linearGradient>
      </defs>
      <circle cx="32" cy="32" r="27" fill="none" stroke={`url(#${id})`} strokeWidth="3.5" />
      <path d="M32 18 43 43h-6.5L32 31.5 27.5 43H21z" fill={`url(#${id})`} stroke={`url(#${id})`} strokeWidth="2" strokeLinejoin="round" />
    </svg>
  )
}