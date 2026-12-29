import ArchonMark from './ArchonMark'
import { CloseIcon, PlusIcon, TrashIcon } from './Icons'
import { Bolt } from './AutomationIcons'

export default function Sidebar({ chats, activeId, view = 'chat', onNew, onSelect, onDelete, open, onClose, onOpenUsage, onOpenDevices, onOpenAutomations }) {
  const onAutomations = view === 'automations'
  return (
    <>
      {/* Mobile scrim */}
      <div
        onClick={onClose}
        className={`fixed inset-0 z-30 bg-black/60 transition-opacity lg:hidden ${
          open ? 'opacity-100' : 'pointer-events-none opacity-0'
        }`}
      />

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-[280px] max-w-[85vw] flex-col border-r border-line bg-sidebar transition-transform duration-300 lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Brand */}
        <div className="flex h-16 shrink-0 items-center justify-between px-5">
          <div className="flex items-center gap-2.5">
            <ArchonMark size={24} />
            <span className="roll font-brand text-[28px] font-black uppercase tracking-wide text-text"><span data-t="Archon">Archon</span></span>
          </div>
          <button onClick={onClose} aria-label="Close sidebar" className="rounded-full p-1.5 text-mute hover:text-text lg:hidden">
            <CloseIcon />
          </button>
        </div>

        {/* New conversation, Automations */}
        <div className="space-y-2 px-4 pb-4">
          <button
            onClick={() => {
              onNew()
              onClose()
            }}
            className="rollhost flex w-full items-center justify-center gap-2 rounded-full border border-line bg-card px-4 py-2.5 text-sm font-medium text-text transition-colors hover:border-gold/60 hover:bg-klein/25"
          >
            <PlusIcon className="text-gold" />
            <span className="roll"><span data-t="New conversation">New conversation</span></span>
          </button>
          <button
            onClick={() => {
              onOpenAutomations?.()
              onClose()
            }}
            aria-current={onAutomations ? 'page' : undefined}
            className={`rollhost flex w-full items-center justify-center gap-2 rounded-full border px-4 py-2.5 text-sm font-medium text-text transition-colors hover:border-gold/60 hover:bg-klein/25 ${
              onAutomations ? 'border-gold/70 bg-klein/25' : 'border-line bg-card'
            }`}
          >
            <Bolt width={16} height={16} className="text-gold" />
            <span className="roll"><span data-t="Automations">Automations</span></span>
          </button>
        </div>

        {/* Archive */}
        <div className="px-5 pb-2 text-xs font-medium text-mute">Archive</div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-3">
          {chats.length === 0 && (
            <p className="px-2 py-2 text-[13px] leading-relaxed text-mute">
              No conversations yet. They will appear here once you send a message.
            </p>
          )}
          {chats.map((c) => {
            const isActive = c.id === activeId
            return (
              <div
                key={c.id}
                className={`group relative flex items-center rounded-2xl transition-colors ${
                  isActive ? 'bg-card' : 'hover:bg-card/60'
                }`}
              >
                {isActive && <span className="absolute left-0 top-2 h-[calc(100%-16px)] w-0.5 rounded-full bg-gold" />}
                <button
                  onClick={() => {
                    onSelect(c.id)
                    onClose()
                  }}
                  className={`min-w-0 flex-1 truncate rounded-2xl px-4 py-2.5 text-left text-[14px] ${
                    isActive ? 'font-medium text-text' : 'text-mute group-hover:text-text'
                  }`}
                >
                  {c.title}
                </button>
                <button
                  onClick={() => onDelete(c.id)}
                  aria-label={`Delete ${c.title}`}
                  className={`mr-1.5 rounded-full p-1.5 text-mute transition-colors [@media(pointer:coarse)]:p-2.5 hover:text-danger ${
                    isActive ? '' : 'opacity-0 focus-visible:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100'
                  }`}
                >
                  <TrashIcon />
                </button>
              </div>
            )
          })}
        </nav>

        {/* Providers and usage */}
        <div className="border-t border-line px-4 py-4">
          <button
            onClick={() => {
              onOpenUsage?.()
              onClose()
            }}
            className="rollhost flex w-full items-center justify-between gap-2 rounded-full border border-line bg-card px-4 py-2.5 text-sm font-medium text-text transition-colors hover:border-gold/60 hover:bg-klein/25"
          >
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-gold" />
              <span className="roll"><span data-t="Providers &amp; usage">Providers &amp; usage</span></span>
            </span>
            <span aria-hidden="true" className="text-mute">↗</span>
          </button>
          <p className="mt-2 px-2 text-[12px] leading-relaxed text-mute">
            Quota, reset times and discontinued models.
          </p>
          <button
            onClick={() => {
              onOpenDevices?.()
              onClose()
            }}
            className="rollhost mt-3 flex w-full items-center justify-between gap-2 rounded-full border border-line bg-card px-4 py-2.5 text-sm font-medium text-text transition-colors hover:border-gold/60 hover:bg-klein/25"
          >
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-klein" />
              <span className="roll"><span data-t="Devices">Devices</span></span>
            </span>
            <span aria-hidden="true" className="text-mute">↗</span>
          </button>
        </div>
      </aside>
    </>
  )
}
