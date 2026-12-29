import { useEffect, useRef } from 'react'

function Reactor() {
  return (
    <div className="reactor" aria-hidden="true">
      <svg viewBox="0 0 400 400" fill="none">
        <circle className="ring-pulse" cx="200" cy="200" r="120" stroke="#dcefff" strokeWidth="1" />
        <circle className="ring-draw" cx="200" cy="200" r="192" stroke="#8fc4ff" strokeWidth="1.5" strokeOpacity="0.55" />
        <g className="ring ring-c">
          <circle cx="200" cy="200" r="172" stroke="#dcefff" strokeWidth="3.5" strokeDasharray="0.1 12" strokeLinecap="round" />
        </g>
        <g className="ring ring-a">
          <circle cx="200" cy="200" r="150" stroke="#e8f4ff" strokeWidth="3" strokeDasharray="90 60 14 60" strokeLinecap="round" />
        </g>
        <g className="ring ring-b">
          <circle cx="200" cy="200" r="124" stroke="#a9d6ff" strokeWidth="1.5" strokeOpacity="0.7" />
          <circle className="orb" cx="200" cy="76" r="8" fill="#bfe2ff" />
        </g>
        <circle cx="200" cy="200" r="98" stroke="#a9d6ff" strokeWidth="1" strokeOpacity="0.35" />
      </svg>
      <div className="absolute inset-0 flex items-center justify-center">
        <h1 className="awaiting">
          <span className="ln"><span style={{ '--i': 0 }}>Awaiting</span></span>
          <span className="ln tail">
            <span style={{ '--i': 1 }}>orders</span>
            <i className="pill-caret" />
          </span>
        </h1>
      </div>
    </div>
  )
}

export default function Hero({ awake }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    const move = (e) => {
      if (e.pointerType !== 'mouse') return
      el.style.setProperty('--px', ((e.clientX / window.innerWidth - 0.5) * 2).toFixed(3))
      el.style.setProperty('--py', ((e.clientY / window.innerHeight - 0.5) * 2).toFixed(3))
    }
    window.addEventListener('pointermove', move)
    return () => window.removeEventListener('pointermove', move)
  }, [])

  return (
    <div ref={ref} className={`stage grid min-h-full flex-1 place-items-center px-4 ${awake ? 'awake' : ''}`}>
      <div className="wordmark" aria-hidden="true">
        {'Archon'.split('').map((c, i) => (
          <span key={i} style={{ '--i': i, '--k': [-30, -18, -6, 10, 22, 34][i] }}>{c}</span>
        ))}
      </div>
      <Reactor />
    </div>
  )
}