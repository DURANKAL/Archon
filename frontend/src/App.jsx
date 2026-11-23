import { useEffect, useState } from 'react'
import SwarmCursor from './components/SwarmCursor'
import Sidebar from './components/Sidebar'
import ChatWindow from './components/ChatWindow'
import Preloader from './components/Preloader'
import Cursor from './components/Cursor'
import { useChat } from './hooks/useChat'

export default function App() {
  const { chats, active, activeId, generating, send, stop, newChat, selectChat, deleteChat, clearChat } = useChat()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem('archon.sidebar') === 'collapsed' } catch { return false }
  })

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
    <div className="flex h-full w-full bg-base">
      <Preloader />
      <Cursor />

      <div className={`sidebar-wrap ${collapsed ? 'collapsed' : ''}`}>
        <Sidebar
          chats={chats}
          activeId={activeId}
          onNew={newChat}
          onSelect={selectChat}
          onDelete={deleteChat}
          open={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
        />
      </div>

      <div className="grain relative flex min-w-0 flex-1 overflow-hidden">
        <div className="blob b1" aria-hidden="true" />
        <div className="blob b2" aria-hidden="true" />
        <div className="blob b3" aria-hidden="true" />

        <SwarmCursor
          style={{ position: 'absolute', inset: 0, opacity: 1, pointerEvents: 'none' }}
          count={240}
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

        <ChatWindow
          chat={active}
          generating={generating}
          onSend={send}
          onStop={stop}
          onClear={clearChat}
          onOpenSidebar={() => setSidebarOpen(true)}
          sidebarCollapsed={collapsed}
          onToggleSidebar={() => setCollapsed((c) => !c)}
        />
      </div>
    </div>
  )
}
