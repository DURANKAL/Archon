import { useId } from 'react'

// Simplified marks for the apps an automation can talk to. Drawn here so the screen needs no image files.

const Svg = ({ size, children, ...p }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" {...p}>
    {children}
  </svg>
)

export const Gmail = ({ size = 24 }) => (
  <Svg size={size}>
    <path fill="#EA4335" d="M2 6.200C2 4.500 3.900 3.500 5.300 4.500L12 9.500l6.700-5C20.100 3.500 22 4.500 22 6.200v1.100l-10 7.500L2 7.300Z" />
    <path fill="#4285F4" d="M2 7.300 6.200 10.500V20H3a1 1 0 0 1-1-1Z" />
    <path fill="#34A853" d="M22 7.300 17.800 10.500V20H21a1 1 0 0 0 1-1Z" />
    <path fill="#FBBC04" d="M17.800 4.900v5.600L22 7.300V6.200c0-.6-.2-1.100-.6-1.500Z" />
  </Svg>
)

export const Slack = ({ size = 24 }) => (
  <Svg size={size}>
    <rect x="8" y="3" width="3" height="9" rx="1.500" fill="#36C5F0" />
    <circle cx="4.500" cy="9.500" r="1.500" fill="#36C5F0" />
    <rect x="13" y="12" width="3" height="9" rx="1.500" fill="#2EB67D" />
    <circle cx="19.500" cy="14.500" r="1.500" fill="#2EB67D" />
    <rect x="3" y="13" width="9" height="3" rx="1.500" fill="#ECB22E" />
    <circle cx="9.500" cy="19.500" r="1.500" fill="#ECB22E" />
    <rect x="12" y="8" width="9" height="3" rx="1.500" fill="#E01E5A" />
    <circle cx="14.500" cy="4.500" r="1.500" fill="#E01E5A" />
  </Svg>
)

export const Notion = ({ size = 24 }) => (
  <Svg size={size}>
    <rect x="3" y="3" width="18" height="18" rx="3.500" fill="#fff" />
    <rect x="3.500" y="3.500" width="17" height="17" rx="3" fill="none" stroke="#111" strokeWidth="1.200" />
    <path d="M8 17V7h1.600l4.800 7V7H16v10h-1.600L9.600 10v7Z" fill="#111" />
  </Svg>
)

export const GoogleCalendar = ({ size = 24 }) => (
  <Svg size={size}>
    <rect x="3" y="3" width="18" height="18" rx="3.500" fill="#fff" />
    <path d="M3 6.500A3.500 3.500 0 0 1 6.500 3h11A3.500 3.500 0 0 1 21 6.500V8H3Z" fill="#4285F4" />
    <path d="M21 8v9.500a3.500 3.500 0 0 1-3.500 3.500H17v-3.500Z" fill="#FBBC04" />
    <path d="M3 17.500V8h0v9.500A3.500 3.500 0 0 0 6.500 21H7v-3.500Z" fill="#34A853" />
    <path d="M7 21h10v-3.500H7Z" fill="#EA4335" opacity=".9" />
    <text x="12" y="16.200" textAnchor="middle" fontSize="8.500" fontWeight="700" fontFamily="Manrope, Arial, sans-serif" fill="#4285F4">31</text>
  </Svg>
)

export const GoogleDrive = ({ size = 24 }) => (
  <Svg size={size}>
    <path fill="#0F9D58" d="M8.200 3 2 13.800l3.300 5.500 6.400-10.700Z" />
    <path fill="#FFBA00" d="M8.200 3h7.600L22 13.800h-7.600Z" />
    <path fill="#4285F4" d="M5.300 19.300 8.600 13.800H22l-3.300 5.500Z" />
  </Svg>
)

export const GitHub = ({ size = 24 }) => (
  <Svg size={size}>
    <path
      fill="#fff"
      d="M12 .297c-6.630 0-12 5.373-12 12 0 5.303 3.438 9.800 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.040-.015-2.040-3.338.724-4.042-1.610-4.042-1.610C4.422 18.070 3.633 17.700 3.633 17.700c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.070 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.760-1.605-2.665-.3-5.466-1.332-5.466-5.930 0-1.310.465-2.380 1.235-3.220-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.300 1.230.96-.267 1.980-.399 3-.405 1.020.006 2.040.138 3 .405 2.280-1.552 3.285-1.230 3.285-1.230.645 1.653.24 2.873.12 3.176.765.84 1.230 1.910 1.230 3.220 0 4.610-2.805 5.625-5.475 5.920.42.36.81 1.096.81 2.220 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"
    />
  </Svg>
)

export const Discord = ({ size = 24 }) => (
  <Svg size={size}>
    <path
      fill="#5865F2"
      d="M4.500 6.200C6.600 4.700 8.600 4.200 9.800 4l.6 1.300a14 14 0 0 1 3.200 0l.6-1.300c1.200.2 3.200.7 5.300 2.200 1.900 3.100 2.700 6.600 2.400 10.400-1.500 1.100-3.100 1.800-4.800 2.300l-1.100-1.800c.5-.2 1-.4 1.500-.8l-.4-.3c-2.700 1.300-5.700 1.300-8.400 0l-.4.300c.5.400 1 .6 1.500.8l-1.100 1.800c-1.700-.5-3.300-1.200-4.800-2.300-.3-3.800.5-7.300 2.400-10.400Z"
    />
    <ellipse cx="8.800" cy="12.200" rx="1.700" ry="1.900" fill="#fff" />
    <ellipse cx="15.200" cy="12.200" rx="1.700" ry="1.900" fill="#fff" />
  </Svg>
)

// A six-loop blossom for the "write with AI" automations.
export const Blossom = ({ size = 24 }) => (
  <Svg size={size}>
    <g fill="none" stroke="#fff" strokeWidth="1.500">
      {[0, 60, 120, 180, 240, 300].map((deg) => (
        <rect key={deg} x="9" y="2.800" width="6" height="9.600" rx="3" transform={`rotate(${deg} 12 12)`} />
      ))}
    </g>
  </Svg>
)

// Purple "document with lines" artwork that fills its whole tile.
export const SummaryArt = ({ size = 24 }) => {
  const id = useId()
  return (
    <Svg size={size}>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#c49bff" />
          <stop offset="1" stopColor="#7647ff" />
        </linearGradient>
      </defs>
      <rect width="24" height="24" rx="6.500" fill={`url(#${id})`} />
      <rect x="6.500" y="5.500" width="11" height="13" rx="2" fill="none" stroke="#fff" strokeWidth="1.400" />
      <path d="M9.200 9.600h5.600M9.200 12.200h5.600M9.200 14.800h3.400" stroke="#fff" strokeWidth="1.400" strokeLinecap="round" />
    </Svg>
  )
}

export const Mail = ({ size = 24 }) => (
  <Svg size={size}>
    <rect x="3" y="5.500" width="18" height="13" rx="2.500" fill="none" stroke="#d6e8ff" strokeWidth="1.500" />
    <path d="m4 7.500 8 6 8-6" fill="none" stroke="#d6e8ff" strokeWidth="1.500" strokeLinecap="round" strokeLinejoin="round" />
  </Svg>
)

const ICONS = {
  gmail: Gmail,
  slack: Slack,
  notion: Notion,
  calendar: GoogleCalendar,
  drive: GoogleDrive,
  github: GitHub,
  discord: Discord,
  blossom: Blossom,
  summary: SummaryArt,
  mail: Mail,
}

export function BrandIcon({ name, size = 24 }) {
  const Icon = ICONS[name]
  return Icon ? <Icon size={size} /> : null
}
