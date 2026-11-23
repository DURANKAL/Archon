import ArchonMark from './ArchonMark'
import { CloseIcon, PlusIcon, TrashIcon } from './Icons'

export default function Sidebar({ chats, activeId, onNew, onSelect, onDelete, open, onClose }) {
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

        {/* New conversation */}
        <div className="px-4 pb-4">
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
                  className={`mr-1.5 rounded-full p-1.5 text-mute transition-colors hover:text-danger ${
                    isActive ? '' : 'opacity-0 focus-visible:opacity-100 group-hover:opacity-100'
                  }`}
                >
                  <TrashIcon />
                </button>
              </div>
            )
          })}
        </nav>

        {/* Status */}
        <div className="border-t border-line px-5 py-4">
          <div className="flex items-center gap-2 text-[13px] font-medium text-text">
            <span className="h-1.5 w-1.5 rounded-full bg-gold" />
            Simulation mode
          </div>
          <p className="mt-1 text-[13px] text-mute">Replies are sample text until the backend is connected.</p>
        </div>
      </aside>
    </>
  )
}
