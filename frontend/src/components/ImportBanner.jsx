import { useState } from 'react'
import { importAlreadyHandled, importLocalChats, readLocalChats, skipImport } from '../lib/importLocal'
import { ApiError } from '../lib/api'

// Offered once per browser, only when the old version left chats in localStorage.
export default function ImportBanner({ onImported }) {
  const [count] = useState(() => (importAlreadyHandled() ? 0 : readLocalChats().length))
  const [phase, setPhase] = useState(count > 0 ? 'ask' : 'hidden') // ask | working | done | failed | hidden
  const [progress, setProgress] = useState('')
  const [result, setResult] = useState(null)

  if (phase === 'hidden') return null

  const run = async () => {
    setPhase('working')
    try {
      const r = await importLocalChats((d, t) => setProgress(`${d} of ${t}`))
      setResult(r)
      setPhase('done')
      onImported?.()
    } catch (e) {
      setResult(e instanceof ApiError ? e.message : 'The import failed.')
      setPhase('failed')
    }
  }
  const skip = () => {
    skipImport()
    setPhase('hidden')
  }

  const btn = 'rounded-full border px-4 py-1.5 text-sm font-semibold transition-colors'
  return (
    <div
      role="status"
      className="rise fixed left-1/2 top-[max(1rem,env(safe-area-inset-top))] z-50 w-[min(30rem,calc(100vw-1.5rem))] -translate-x-1/2 rounded-3xl border border-line bg-card/95 p-4 shadow-2xl backdrop-blur-md"
    >
      {phase === 'ask' && (
        <>
          <p className="m-0 text-[14px] leading-relaxed text-text">
            This browser still holds <b>{count}</b> {count === 1 ? 'conversation' : 'conversations'} from the old version.
            Move {count === 1 ? 'it' : 'them'} to the server so every device can see {count === 1 ? 'it' : 'them'}?
          </p>
          <p className="mb-3 mt-1 text-[12px] text-mute">The copy in this browser is kept. Importing twice never duplicates anything.</p>
          <div className="flex gap-2">
            <button onClick={run} className={`${btn} border-gold text-gold hover:bg-gold hover:text-base`}>Import</button>
            <button onClick={skip} className={`${btn} border-line text-mute hover:text-text`}>Skip</button>
          </div>
        </>
      )}
      {phase === 'working' && <p className="m-0 text-[14px] text-text">Importing… {progress}</p>}
      {phase === 'done' && (
        <>
          <p className="m-0 text-[14px] text-text">
            Imported {result.imported} {result.imported === 1 ? 'conversation' : 'conversations'} ({result.messages} messages)
            {result.skipped ? `, ${result.skipped} already on the server` : ''}.
          </p>
          <button onClick={() => setPhase('hidden')} className={`${btn} mt-3 border-line text-mute hover:text-text`}>Close</button>
        </>
      )}
      {phase === 'failed' && (
        <>
          <p className="m-0 text-[14px] text-signal">The import stopped: {result}</p>
          <div className="mt-3 flex gap-2">
            <button onClick={run} className={`${btn} border-gold text-gold hover:bg-gold hover:text-base`}>Try again</button>
            <button onClick={() => setPhase('hidden')} className={`${btn} border-line text-mute hover:text-text`}>Close</button>
          </div>
        </>
      )}
    </div>
  )
}
