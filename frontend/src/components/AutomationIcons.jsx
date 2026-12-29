// Interface icons for the Automations screen. Same system as Icons.jsx: 24px grid, round caps, currentColor.
const base = {
  width: 20,
  height: 20,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.7,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
}

export const Search = (p) => (
  <svg {...base} {...p}>
    <circle cx="11" cy="11" r="6.5" />
    <path d="m20 20-4.2-4.2" />
  </svg>
)
export const Grid = (p) => (
  <svg {...base} {...p}>
    <rect x="4" y="4" width="6.5" height="6.5" rx="1.6" />
    <rect x="13.5" y="4" width="6.5" height="6.5" rx="1.6" />
    <rect x="4" y="13.5" width="6.5" height="6.5" rx="1.6" />
    <rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.6" />
  </svg>
)
export const List = (p) => (
  <svg {...base} {...p}>
    <path d="M9 6.5h11M9 12h11M9 17.5h11" />
    <circle cx="4.5" cy="6.5" r="1" fill="currentColor" stroke="none" />
    <circle cx="4.5" cy="12" r="1" fill="currentColor" stroke="none" />
    <circle cx="4.5" cy="17.5" r="1" fill="currentColor" stroke="none" />
  </svg>
)
export const Workflow = (p) => (
  <svg {...base} {...p}>
    <circle cx="5" cy="6" r="2" />
    <circle cx="5" cy="18" r="2" />
    <circle cx="19" cy="12" r="2" />
    <path d="M7 6h3.5A3.5 3.5 0 0 1 14 9.5V10a2 2 0 0 0 2 2h1M7 18h3.5a3.5 3.5 0 0 0 3.5-3.5V14a2 2 0 0 1 2-2h1" />
  </svg>
)
export const Briefcase = (p) => (
  <svg {...base} {...p}>
    <rect x="3.5" y="7.5" width="17" height="12" rx="2.5" />
    <path d="M9 7.5V6a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 6v1.5M3.5 13h17" />
  </svg>
)
export const Chat = (p) => (
  <svg {...base} {...p}>
    <path d="M12 4.5c-4.7 0-8.5 3.1-8.5 7 0 2.1 1.1 4 2.9 5.300L5.500 20l3.600-1.700c.9.2 1.900.3 2.900.3 4.700 0 8.500-3.100 8.500-7s-3.800-7-8.500-7Z" />
  </svg>
)
export const Cloud = (p) => (
  <svg {...base} {...p}>
    <path d="M7 18.5a4.500 4.500 0 0 1-.5-8.970A6 6 0 0 1 18 10.500a4 4 0 0 1-.5 8Z" />
  </svg>
)
export const Code = (p) => (
  <svg {...base} {...p}>
    <path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.500 5.500l-3 13" />
  </svg>
)
export const Calendar = (p) => (
  <svg {...base} {...p}>
    <rect x="3.5" y="5" width="17" height="15" rx="3" />
    <path d="M3.500 10h17M8 3.500v3M16 3.500v3" />
    <path d="M8 14h.01M12 14h.01M16 14h.01" strokeWidth="2.2" />
  </svg>
)
export const ChevronDown = (p) => (
  <svg {...base} {...p}>
    <path d="m6 9 6 6 6-6" />
  </svg>
)
export const ChevronRight = (p) => (
  <svg {...base} {...p}>
    <path d="m9 6 6 6-6 6" />
  </svg>
)
export const Clock = (p) => (
  <svg {...base} {...p}>
    <circle cx="12" cy="12" r="8" />
    <path d="M12 7.500V12l3 2" />
  </svg>
)
export const Play = (p) => (
  <svg {...base} {...p}>
    <path d="M8.500 5.500v13l10-6.500Z" fill="currentColor" />
  </svg>
)
export const Dots = (p) => (
  <svg {...base} {...p}>
    <circle cx="5.500" cy="12" r="1.600" fill="currentColor" stroke="none" />
    <circle cx="12" cy="12" r="1.600" fill="currentColor" stroke="none" />
    <circle cx="18.500" cy="12" r="1.600" fill="currentColor" stroke="none" />
  </svg>
)
export const Plus = (p) => (
  <svg {...base} {...p}>
    <path d="M12 5v14M5 12h14" />
  </svg>
)
export const Bolt = (p) => (
  <svg {...base} {...p}>
    <path d="M13 2.500 5 13.500h6l-1 8 8-11h-6Z" />
  </svg>
)
// Four-point sparkle, filled.
export const Sparkle = (p) => (
  <svg {...base} {...p}>
    <path d="M12 2c.6 4.800 2.600 8.100 8 10-5.400 1.900-7.400 5.200-8 10-.6-4.800-2.600-8.100-8-10 5.400-1.900 7.400-5.200 8-10Z" fill="currentColor" stroke="none" />
  </svg>
)
export const Flame = ({ size = 18, ...p }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" {...p}>
    <defs>
      <linearGradient id="flame-g" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#ffd36b" />
        <stop offset="1" stopColor="#ff5a2a" />
      </linearGradient>
    </defs>
    <path d="M12.500 2c.6 3.200-1.400 4.800-3 7-1.500 2-2.100 3.800-1.100 6.300A5.500 5.500 0 0 0 18.500 15c.3-2.600-1-4.500-2.300-6 .2 1.600-.2 2.600-1 3.400.5-3.400-.4-7.400-2.700-10.400Z" fill="url(#flame-g)" />
  </svg>
)
