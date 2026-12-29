import { useCallback, useEffect, useRef, useState } from 'react'
import Hero from './Hero'
import MessageBubble from './MessageBubble'
import ChatInput from './ChatInput'

export default function ChatWindow({ chat, generating, loading, notice, onDismissNotice, onSend, onStop, onClear, onOpenSidebar, sidebarCollapsed, onToggleSidebar, onOpenUsage }) {
  const [typing, setTyping] = useState(false)
  const scroller = useRef(null)
  const messages = chat?.messages ?? []
  const empty = messages.length === 0
  const lastText = messages.at(-1)?.content

  const onTyping = useCallback((v) => setTyping(v), [])

  // Follow the conversation; jump (don't animate) while tokens stream in.
  useEffect(() => {
    const el = scroller.current
    if (!el) return
    el.scrollTo({ top: el.scrollHeight, behavior: generating ? 'auto' : 'smooth' })
  }, [messages.length, lastText, generating])

  return (
    <section className="relative z-10 flex min-w-0 flex-1 flex-col">
      <header className="flex h-[calc(4rem+env(safe-area-inset-top))] shrink-0 items-center gap-3 px-5 pt-[env(safe-area-inset-top)] sm:px-7">
        {/* Phones and tablets: open the drawer */}
        <button
          type="button"
          onClick={onOpenSidebar}
          aria-label="Open menu"
          className="-ml-2 grid h-10 w-10 place-items-center rounded-full text-mute transition-colors hover:text-gold lg:hidden"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M4 7h16M4 12h16M4 17h10" />
          </svg>
        </button>
        {/* Desktop: collapse the sidebar */}
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={sidebarCollapsed ? 'Show sidebar' : 'Hide sidebar'}
          aria-pressed={!sidebarCollapsed}
          title={sidebarCollapsed ? 'Show sidebar (Ctrl+B)' : 'Hide sidebar (Ctrl+B)'}
          className="-ml-2 hidden h-10 w-10 place-items-center rounded-full text-mute transition-colors hover:text-gold lg:grid"
        >
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <rect x="3" y="4" width="18" height="16" rx="5" />
            <path d="M9.5 4v16" />
          </svg>
        </button>
        <h2 className="m-0 truncate font-display text-sm font-bold">
          {chat?.title ?? 'New conversation'}
        </h2>

        <div className="ml-auto flex items-center gap-2">
          {/* Providers and usage: always reachable, even with the sidebar hidden */}
          <button
            type="button"
            onClick={onOpenUsage}
            aria-label="Providers and usage"
            title="Providers and usage"
            className="grid h-10 w-10 place-items-center rounded-full text-mute transition-colors hover:text-gold"
          >
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M4 19V10M10 19V5M16 19v-7M22 19H2" />
            </svg>
          </button>
          {!empty && (
            <button
              type="button"
              onClick={() => onClear(chat?.id)}
              className="fill-btn rounded-full border border-line px-4 py-1.5 text-sm text-mute"
            >
              Clear
            </button>
          )}
        </div>
      </header>

      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto" aria-live="polite">
        {empty && loading ? null : empty ? (
          <Hero awake={typing} />
        ) : (
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-7 px-5 py-8">
            {messages.map((m, i) => (
              <MessageBubble key={m.key ?? m.id ?? i} message={m} />
            ))}
          </div>
        )}
      </div>

      {notice && (
        <div role="alert" className="mx-auto mb-1 flex w-full max-w-3xl items-start gap-3 px-5 sm:px-6">
          <p className="m-0 flex-1 rounded-2xl border border-signal bg-card/90 px-4 py-2.5 text-[13px] leading-relaxed text-signal backdrop-blur-md">
            {notice}
          </p>
          <button type="button" onClick={onDismissNotice} aria-label="Dismiss" className="mt-1.5 rounded-full px-2 py-1 text-xs text-mute hover:text-text">
            Dismiss
          </button>
        </div>
      )}

      <ChatInput onSend={onSend} onStop={onStop} generating={generating} focusKey={chat?.id} onTyping={onTyping} />
    </section>
  )
}