import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../lib/api'
import { importLocalChats, readLocalChats } from '../lib/importLocal'
import './usage.css'
import './access.css'

function ago(iso) {
  if (!iso) return 'never'
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (s < 90) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}

export default function DevicesPanel({ open, onClose, onSignedOut, onImported }) {
  const [devices, setDevices] = useState(null)
  const [code, setCode] = useState(null)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)
  const closeRef = useRef(null)
  const [localCount, setLocalCount] = useState(0)

  const load = useCallback(async () => {
    try {
      setDevices(await api.listDevices())
      setError(null)
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) setError(e.message)
    }
  }, [])

  useEffect(() => {
    if (!open) return undefined
    setCode(null)
    setMessage(null)
    setLocalCount(readLocalChats().length)
    load()
    closeRef.current?.focus()
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose, load])

  if (!open) return null

  const guard = async (fn) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await fn()
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) setError(e.message || 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  const makeCode = () => guard(async () => setCode(await api.createPairingCode()))
  const revoke = (d) =>
    guard(async () => {
      if (!window.confirm(`Sign out "${d.name}"? It will have to pair again.`)) return
      await api.revokeDevice(d.id)
      await load()
    })
  const signOut = () =>
    guard(async () => {
      if (!window.confirm('Sign this device out? You will need a new pairing code to use Archon here again.')) return
      await api.logout()
      onSignedOut?.()
    })
  const runImport = () =>
    guard(async () => {
      const r = await importLocalChats()
      setMessage(`Imported ${r.imported} ${r.imported === 1 ? 'conversation' : 'conversations'}${r.skipped ? `, ${r.skipped} already on the server` : ''}.`)
      onImported?.()
    })

  const until = code ? new Date(code.expires_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : null

  return (
    <div className="u-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="u-panel select-text" role="dialog" aria-modal="true" aria-labelledby="d-title">
        <header className="u-top">
          <div>
            <h2 id="d-title">Devices</h2>
            <p className="u-sub">Phones and computers allowed to use this Archon.</p>
          </div>
          <button ref={closeRef} className="u-close" onClick={onClose} aria-label="Close devices panel">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </header>

        {error && <p className="u-error">{error}</p>}
        {message && <p className="u-ok">{message}</p>}

        <ul className="u-list">
          {devices === null && <li className="u-card"><p className="u-line">Loading…</p></li>}
          {devices?.map((d) => (
            <li key={d.id} className="u-card">
              <div className="u-head">
                <div>
                  <h3 className="u-name">{d.name}</h3>
                  <p className="u-model">last seen {ago(d.last_seen_at)} · paired {ago(d.created_at)}</p>
                </div>
                {d.current && <span className="u-chip ok"><i aria-hidden="true" />This device</span>}
              </div>
              <div className="u-actions" style={{ margin: 0 }}>
                {d.current ? (
                  <button className="u-btn danger" disabled={busy} onClick={signOut}>Sign out</button>
                ) : (
                  <button className="u-btn danger" disabled={busy} onClick={() => revoke(d)}>Revoke</button>
                )}
              </div>
            </li>
          ))}
        </ul>

        <h3 className="u-section">Add another device</h3>
        {code ? (
          <div style={{ display: 'grid', gap: '0.6rem' }}>
            <p className="u-code select-text">{code.code}</p>
            <p className="u-line">Enter it on the new device before {until}. It works once.</p>
          </div>
        ) : (
          <div className="u-actions">
            <button className="u-btn" disabled={busy} onClick={makeCode}>Create pairing code</button>
            <span className="u-hint">Valid for a few minutes, one use.</span>
          </div>
        )}

        {localCount > 0 && (
          <>
            <h3 className="u-section">This browser</h3>
            <div className="u-actions">
              <button className="u-btn" disabled={busy} onClick={runImport}>Import {localCount} old {localCount === 1 ? 'chat' : 'chats'}</button>
              <span className="u-hint">From the old version. Repeating it never duplicates.</span>
            </div>
          </>
        )}
      </aside>
    </div>
  )
}
