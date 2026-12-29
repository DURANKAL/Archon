import { useState } from 'react'
import ArchonMark from './ArchonMark'
import { api, ApiError } from '../lib/api'

// A readable default such as "iPhone · Safari", so the devices list means something later.
function guessDeviceName() {
  const ua = navigator.userAgent
  const os = /iPhone/.test(ua) ? 'iPhone' : /iPad/.test(ua) ? 'iPad' : /Android/.test(ua) ? 'Android' : /Windows/.test(ua) ? 'Windows PC' : /Mac OS/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Linux PC' : 'Device'
  const browser = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : ''
  return browser ? `${os} · ${browser}` : os
}

const field =
  'w-full rounded-full border border-line bg-card px-5 py-3 text-base text-text outline-none transition-colors placeholder:text-mute focus:border-gold'

export default function PairingScreen({ onPaired }) {
  const [code, setCode] = useState('')
  const [name, setName] = useState(guessDeviceName)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const clean = code.replace(/[^A-Za-z0-9]/g, '')
  const ready = clean.length === 8 && name.trim().length > 0 && !busy

  const submit = async (e) => {
    e.preventDefault()
    if (!ready) return
    setBusy(true)
    setError(null)
    try {
      await api.pair(clean, name.trim())
      // Confirm the browser really kept the session cookie (a Secure cookie is dropped on plain http).
      if (!(await onPaired())) {
        setError(
          'The code was accepted, but this browser did not keep the sign-in. Open Archon over https, or set COOKIE_SECURE=false in backend/.env for plain-http development.',
        )
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Pairing failed. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grain relative flex min-w-0 flex-1 items-center justify-center overflow-hidden px-5 py-10">
      <div className="blob b1" aria-hidden="true" />
      <div className="blob b2" aria-hidden="true" />
      <form
        onSubmit={submit}
        className="rise relative z-10 w-full max-w-sm rounded-[2rem] border border-line bg-card/85 p-7 backdrop-blur-md"
      >
        <div className="mb-5 flex items-center gap-3">
          <ArchonMark size={34} />
          <h1 className="m-0 font-display text-xl font-extrabold tracking-tight">Pair this device</h1>
        </div>
        <p className="mb-5 text-[14px] leading-relaxed text-mute">
          On the computer that runs Archon, open a terminal in the backend folder and run{' '}
          <code className="select-text rounded bg-black/30 px-1.5 py-0.5 font-mono text-[12.5px] text-gold">python -m app.cli pair</code>
          . Enter the code it prints.
        </p>

        <label className="mb-1.5 block px-2 text-xs text-mute" htmlFor="pair-code">Pairing code</label>
        <input
          id="pair-code"
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase().slice(0, 9))}
          placeholder="ABCD-2345"
          autoComplete="off"
          autoCapitalize="characters"
          autoCorrect="off"
          spellCheck={false}
          autoFocus
          className={`${field} mb-4 text-center font-mono tracking-[0.3em]`}
        />

        <label className="mb-1.5 block px-2 text-xs text-mute" htmlFor="pair-name">Name of this device</label>
        <input
          id="pair-name"
          value={name}
          onChange={(e) => setName(e.target.value.slice(0, 60))}
          autoComplete="off"
          className={`${field} mb-5`}
        />

        {error && (
          <p role="alert" className="mb-4 rounded-2xl border border-signal px-4 py-2.5 text-[13px] leading-relaxed text-signal">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={!ready}
          className="metal w-full rounded-full px-5 py-3 text-[15px] font-bold transition-opacity disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? 'Pairing…' : 'Pair'}
        </button>
      </form>
    </div>
  )
}
