import { useId } from 'react'
import { BrandIcon } from './BrandIcons'
import { Plus } from './AutomationIcons'

// The glowing sphere, its orbit rings and the app tiles that float around it.
// Everything is positioned on a 740 x 480 stage with the sphere at (360, 232); automations.css scales the stage.
const CX = 360
const CY = 232

const RINGS = [
  { rx: 312, ry: 108, rot: -12, opacity: 0.75, nodes: [3.7, 5.6] },
  { rx: 252, ry: 88, rot: 9, opacity: 0.55, nodes: [1.1, 4.4] },
  { rx: 192, ry: 64, rot: -4, opacity: 0.42, nodes: [2.6] },
]

const TILES = [
  { k: 'gmail', dx: -170, dy: -132, s: 76, d: 0 },
  { k: 'slack', dx: 52, dy: -165, s: 70, d: 1.2 },
  { k: 'notion', dx: 200, dy: -80, s: 72, d: 2.1 },
  { k: 'calendar', dx: 306, dy: 20, s: 78, d: 0.6 },
  { k: 'plus', dx: 339, dy: 118, s: 62, d: 1.8 },
  { k: 'drive', dx: 180, dy: 103, s: 80, d: 2.6 },
  { k: 'github', dx: -199, dy: 91, s: 78, d: 1.5 },
  { k: 'discord', dx: -312, dy: 14, s: 80, d: 0.3 },
]

function onRing({ rx, ry, rot }, t) {
  const a = (rot * Math.PI) / 180
  const x = rx * Math.cos(t)
  const y = ry * Math.sin(t)
  return [CX + x * Math.cos(a) - y * Math.sin(a), CY + x * Math.sin(a) + y * Math.cos(a)]
}

export default function AutomationsOrb() {
  const id = useId()
  return (
    <div className="orb-stage" aria-hidden="true">
      <svg className="orb-rings" viewBox="0 0 740 480">
        <defs>
          <linearGradient id={`${id}-ring`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#9fd0ff" stopOpacity="0.15" />
            <stop offset="0.5" stopColor="#d9eeff" />
            <stop offset="1" stopColor="#7db6ff" stopOpacity="0.35" />
          </linearGradient>
        </defs>
        {RINGS.map((r, i) => (
          <g key={i} transform={`rotate(${r.rot} ${CX} ${CY})`}>
            <ellipse cx={CX} cy={CY} rx={r.rx} ry={r.ry} fill="none" stroke={`url(#${id}-ring)`} strokeWidth="1.600" opacity={r.opacity} />
            <ellipse
              className="orb-flow" cx={CX} cy={CY} rx={r.rx} ry={r.ry} fill="none"
              stroke="#e9f5ff" strokeWidth="2.200" strokeLinecap="round" strokeDasharray="1 26" opacity={r.opacity}
              style={{ animationDuration: `${16 + i * 5}s` }}
            />
          </g>
        ))}
        {RINGS.flatMap((r, i) =>
          r.nodes.map((t, j) => {
            const [x, y] = onRing(r, t)
            return <circle key={`${i}-${j}`} cx={x} cy={y} r={j % 2 ? 2.600 : 3.600} fill="#eaf6ff" className="orb-node" />
          }),
        )}
      </svg>

      <div className="orb-beam" />
      <div className="orb-dais"><i /><i /><i /></div>

      <div className="orb-sphere">
        <svg viewBox="0 0 64 64">
          <path d="M37 3 13 36h14l-6 25 30-36H35l5-22Z" fill="#fff" />
        </svg>
      </div>

      {TILES.map((t) => (
        <div
          key={t.k}
          className="orb-tile"
          style={{ left: CX + t.dx, top: CY + t.dy, width: t.s, height: t.s, margin: `${-t.s / 2}px 0 0 ${-t.s / 2}px`, animationDelay: `${-t.d * 1.6}s` }}
        >
          {t.k === 'plus' ? <Plus width="100%" height="100%" strokeWidth={1.800} /> : <BrandIcon name={t.k} />}
        </div>
      ))}
    </div>
  )
}
