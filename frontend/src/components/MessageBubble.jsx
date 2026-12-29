import { useState } from 'react'
import ArchonMark from './ArchonMark'
import TypingIndicator from './TypingIndicator'
import { Markdown } from '../lib/markdown'
import { CheckIcon, CopyIcon } from './Icons'

export default function MessageBubble({ message }) {
  const [copied, setCopied] = useState(false)
  const isUser = message.role === 'user'
  const waiting = message.streaming && message.content === ''

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 1400)
    } catch {
      /* clipboard unavailable */
    }
  }

  if (isUser) {
    return (
      <div className="rise flex justify-end">
        <div className="max-w-[85%] rounded-[1.6rem] rounded-br-lg bg-klein px-5 py-3 text-[15px] leading-relaxed text-text sm:max-w-[75%]">
          <p className="whitespace-pre-wrap break-words">{message.content}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="rise group flex gap-3.5">
      <ArchonMark size={32} className="mt-0.5 shrink-0" />
      <div className="min-w-0 flex-1">
        <div className="mb-1 font-brand text-[15px] font-extrabold uppercase tracking-wider text-mute">Archon</div>
        <div className="text-[15px] leading-relaxed">
          {waiting ? (
            <TypingIndicator />
          ) : (
            <div className={message.streaming ? 'caret' : ''}>
              <Markdown text={message.content} />
            </div>
          )}
        </div>
        {message.stopped && (
          <div className="mt-2 text-xs italic text-mute">Stopped</div>
        )}
        {!message.streaming && message.content && (
          <button
            onClick={copy}
            className="mt-2.5 flex items-center gap-1.5 rounded-full border border-line px-3 py-1 text-xs text-mute transition-colors hover:border-gold hover:text-gold sm:opacity-0 sm:focus-visible:opacity-100 sm:group-hover:opacity-100"
          >
            {copied ? <CheckIcon /> : <CopyIcon />}
            {copied ? 'Copied' : 'Copy'}
          </button>
        )}
      </div>
    </div>
  )
}