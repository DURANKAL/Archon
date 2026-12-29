import { useEffect, useRef, useState } from 'react'
import { SendIcon, StopIcon } from './Icons'
import { useMagnetic } from '../hooks/useMagnetic'

export default function ChatInput({ onSend, onStop, generating, focusKey, onTyping }) {
  const [value, setValue] = useState('')
  const ref = useRef(null)
  const magnet = useMagnetic()

  // Auto-grow up to ~8 lines.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`
  }, [value])

  // Refocus when switching conversations.
  useEffect(() => {
    ref.current?.focus()
  }, [focusKey])

  // Tell the hero when someone is typing.
  useEffect(() => {
    onTyping?.(value.length > 0)
  }, [value, onTyping])

  const submit = async () => {
    if (!value.trim() || generating) return
    const text = value
    setValue('')
    // onSend resolves to false when the message could not be sent: put the text back unless the
    // person has already started typing something else.
    const ok = await onSend(text)
    if (ok === false) setValue((v) => (v === '' ? text : v))
  }

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      submit()
    }
  }

  const canSend = value.trim().length > 0 && !generating

  return (
    <div className="px-4 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-2 sm:px-6">
      <div className="composer mx-auto flex max-w-3xl items-end gap-2 rounded-[1.75rem] border border-line bg-card/85 p-2 backdrop-blur-md">
        <textarea
          ref={ref}
          rows={1}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Give an order"
          aria-label="Message Archon"
          className="max-h-[200px] min-h-[44px] flex-1 resize-none bg-transparent px-4 py-3 text-base leading-snug sm:text-[15px] text-text outline-none placeholder:text-mute"
        />
        <button
          ref={magnet}
          type="button"
          onClick={generating ? onStop : submit}
          disabled={!generating && !canSend}
          aria-label={generating ? 'Stop generating' : 'Send'}
          className={`magnet flex h-11 w-11 shrink-0 items-center justify-center rounded-full disabled:cursor-not-allowed disabled:opacity-30 ${
            generating ? 'bg-signal text-base' : 'metal'
          }`}
        >
          {generating ? <StopIcon size={18} /> : <SendIcon width={18} height={18} strokeWidth={2.4} />}
        </button>
      </div>
    </div>
  )
}