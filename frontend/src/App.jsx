import { useCallback, useEffect, useMemo, useState } from 'react'
import SwarmCursor from './components/SwarmCursor'
import Sidebar from './components/Sidebar'
import ChatWindow from './components/ChatWindow'
import AutomationsView from './components/AutomationsView'
import Preloader from './components/Preloader'
import Cursor from './components/Cursor'
import UsagePanel from './components/UsagePanel'
import DevicesPanel from './components/DevicesPanel'
import ImportBanner from './components/ImportBanner'
import PairingScreen from './components/PairingScreen'
import { useAuth } from './hooks/useAuth'
import { useChat } from './hooks/useChat'

// The signed-in app. It only mounts once this browser is a paired device, so nothing is requested before that.
function Workspace({ onSignedOut }) {
  const { chats, active, activeId, generating, loading, notice, dismissNotice, send, stop, newChat, selectChat, deleteChat, clearChat, reload } = useChat()
  const [view, setView] = useState('chat') // 'chat' | 'automations'
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [usageOpen, setUsageOpen] = useState(false)
  const [devicesOpen, setDevicesOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem('archon.sidebar') === 'collapsed' } catch { return false }
  })

  // Stable callbacks. Workspace re-renders on every streamed token, and the panels list onClose in their
  // effect dependencies, so an inline arrow here would re-run their effects (refetch, wipe the pairing
  // code, steal focus) many times a second while a reply streams.
  const closeSidebar = useCallback(() => setSidebarOpen(false), [])
  const openSidebar = useCallback(() => setSidebarOpen(true), [])
  const openUsage = useCallback(() => setUsageOpen(true), [])
  const closeUsage = useCallback(() => setUsageOpen(false), [])
  const openDevices = useCallback(() => setDevicesOpen(true), [])
  const closeDevices = useCallback(() => setDevicesOpen(false), [])
  const toggleCollapsed = useCallback(() => setCollapsed((c) => !c), [])
  const openAutomations = useCallback(() => setView('automations'), [])
  // Starting or opening a conversation always brings the chat back.
  const startChat = useCallback(() => { newChat(); setView('chat') }, [newChat])
  const openChat = useCallback((id) => { selectChat(id); setView('chat') }, [selectChat])

  // Deletes are hard deletes on the server and there are no backups until Phase 4.7, so ask first.
  const confirmDelete = useCallback(
    (id) => {
      const title = chats.find((c) => c.id === id)?.title
      const label = title ? `"${title}"` : 'this conversation'
      if (window.confirm(`Delete ${label}? This cannot be undone.`)) deleteChat(id)
    },
    [chats, deleteChat],
  )
  const confirmClear = useCallback(
    (id) => {
      if (window.confirm('Clear every message in this conversation? This cannot be undone.')) clearChat(id)
    },
    [clearChat],
  )

  // Phones get a lighter swarm: fewer particles keep the battery and the frame rate happy.
  const particles = useMemo(() => (window.matchMedia('(pointer: coarse)').matches ? 90 : 240), [])

  useEffect(() => {
    try { localStorage.setItem('archon.sidebar', collapsed ? 'collapsed' : 'open') } catch { /* storage unavailable */ }
  }, [collapsed])

  // Ctrl/Cmd + B toggles the sidebar
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        setCollapsed((c) => !c)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <div className={`sidebar-wrap ${collapsed ? 'collapsed' : ''}`}>
        <Sidebar
          chats={chats}
          activeId={view === 'chat' ? activeId : null}
          view={view}
          onNew={startChat}
          onSelect={openChat}
          onDelete={confirmDelete}
          open={sidebarOpen}
          onClose={closeSidebar}
          onOpenUsage={openUsage}
          onOpenDevices={openDevices}
          onOpenAutomations={openAutomations}
        />
      </div>

      <div className="grain relative flex min-w-0 flex-1 overflow-hidden">
        <div className="blob b1" aria-hidden="true" />
        <div className="blob b2" aria-hidden="true" />
        <div className="blob b3" aria-hidden="true" />

        <SwarmCursor
          style={{ position: 'absolute', inset: 0, opacity: 1, pointerEvents: 'none' }}
          count={particles}
          size={2.2}
          spread={95}
          swirl={0.8}
          depth={0.7}
          color="#e9ff7a"
          accentColor="#ff3d8b"
          targets=""
          clickEffect="none"
          idle="roam"
        />

        {/* The chat stays mounted while Automations is open, so a half-written message and the scroll position survive. */}
        <div className={view === 'chat' ? 'contents' : 'hidden'}>
          <ChatWindow
            chat={active}
            generating={generating}
            loading={loading}
            notice={notice}
            onDismissNotice={dismissNotice}
            onSend={send}
            onStop={stop}
            onClear={confirmClear}
            onOpenSidebar={openSidebar}
            sidebarCollapsed={collapsed}
            onToggleSidebar={toggleCollapsed}
            onOpenUsage={openUsage}
          />
        </div>
        {view === 'automations' && (
          <AutomationsView onOpenSidebar={openSidebar} sidebarCollapsed={collapsed} onToggleSidebar={toggleCollapsed} />
        )}
      </div>

      <ImportBanner onImported={reload} />
      <UsagePanel open={usageOpen} onClose={closeUsage} />
      <DevicesPanel open={devicesOpen} onClose={closeDevices} onSignedOut={onSignedOut} onImported={reload} />
    </>
  )
}

function Message({ children, action }) {
  return (
    <div className="grain relative flex min-w-0 flex-1 flex-col items-center justify-center gap-4 px-6 text-center">
      <p className="m-0 max-w-sm text-[15px] leading-relaxed text-mute">{children}</p>
      {action}
    </div>
  )
}

export default function App() {
  const auth = useAuth()

  return (
    <div className="flex h-full w-full bg-base">
      <Preloader />
      <Cursor />
      {auth.status === 'paired' && <Workspace onSignedOut={auth.check} />}
      {auth.status === 'unpaired' && <PairingScreen onPaired={auth.check} />}
      {auth.status === 'loading' && <Message>Connecting…</Message>}
      {auth.status === 'offline' && (
        <Message
          action={
            <button onClick={auth.check} className="fill-btn rounded-full border border-line px-5 py-2 text-sm text-mute">
              Try again
            </button>
          }
        >
          {auth.error} Archon keeps trying every few seconds.
        </Message>
      )}
    </div>
  )
}
