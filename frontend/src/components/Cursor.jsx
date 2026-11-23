import { useEffect, useRef } from 'react'

/*
  Targeting reticle: a small ring with four ticks that spins in the direction you move,
  turns pink and rotates to "lock on" over buttons, and pinches on click.
  A 4px dot marks the exact pointer position. Mouse devices only.
*/
export default function Cursor() {
  const dot = useRef(null)
  const ring = useRef(null)

  useEffect(() => {
    if (!window.matchMedia('(hover: hover) and (pointer: fine)').matches) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

    const root = document.documentElement
    const d = dot.current
    const r = ring.current
    root.classList.add('has-cursor')
    let x = 0, y = 0, rx = 0, ry = 0, ang = 0, off = 0, offT = 0, s = 1, sT = 1, raf = 0, shown = false

    const paint = () => {
      r.style.transform = `translate3d(${rx}px,${ry}px,0) rotate(${ang + off}deg) scale(${s})`
    }

    const move = (e) => {
      if (e.pointerType && e.pointerType !== 'mouse') return
      x = e.clientX
      y = e.clientY
      if (!shown) {
        shown = true
        rx = x
        ry = y
        paint()
        d.style.opacity = r.style.opacity = 1
      }
      d.style.transform = `translate3d(${x}px,${y}px,0)`
    }
    const over = (e) => {
      const hot = !!e.target.closest?.('a,button,textarea,input,[role="button"]')
      r.classList.toggle('hot', hot)
      offT = hot ? 45 : 0
      sT = hot ? 1.45 : 1
    }
    const down = () => { sT *= 0.7 }
    const up = () => { sT = r.classList.contains('hot') ? 1.45 : 1 }
    const leave = () => { d.style.opacity = r.style.opacity = 0; shown = false }

    const tick = () => {
      const dx = x - rx
      rx += dx * 0.28
      ry += (y - ry) * 0.28
      ang += dx * 0.5 // spins with horizontal travel, settles when you stop
      off += (offT - off) * 0.2
      s += (sT - s) * 0.2
      paint()
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)

    window.addEventListener('pointermove', move)
    window.addEventListener('pointerover', over)
    window.addEventListener('pointerdown', down)
    window.addEventListener('pointerup', up)
    root.addEventListener('pointerleave', leave)
    return () => {
      cancelAnimationFrame(raf)
      root.classList.remove('has-cursor')
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerover', over)
      window.removeEventListener('pointerdown', down)
      window.removeEventListener('pointerup', up)
      root.removeEventListener('pointerleave', leave)
    }
  }, [])

  return (
    <>
      <div ref={ring} className="cur ring" aria-hidden="true">
        <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <circle cx="16" cy="16" r="7" />
          <path d="M16 2v5M16 25v5M2 16h5M25 16h5" />
        </svg>
      </div>
      <div ref={dot} className="cur dot" aria-hidden="true" />
    </>
  )
}
