import { useCallback, useEffect, useRef, useState } from 'react'
import { pickReply } from '../lib/fakeReplies'

const STORAGE_KEY = 'archon.chats.v1'
const uid = () => Math.random().toString(36).slice(2, 10)
const titleFrom = (text) => (text.length > 34 ? `${text.slice(0, 34).trim()}…` : text)

function load() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { chats: [], activeId: null }
    const data = JSON.parse(raw)
    // A refresh mid-stream must not leave a message stuck "streaming".
    const chats = (data.chats ?? []).map((c) => ({
      ...c,
      messages: c.messages.map((m) => ({ ...m, streaming: false })),
    }))
    const activeId = chats.some((c) => c.id === data.activeId) ? data.activeId : (chats[0]?.id ?? null)
    return { chats, activeId }
  } catch {
    return { chats: [], activeId: null }
  }
}

export function useChat() {
  const [initial] = useState(load)
  const [chats, setChats] = useState(initial.chats)
  const [activeId, setActiveId] = useState(initial.activeId)
  const [generating, setGenerating] = useState(false)

  const thinkTimer = useRef(null)
  const streamTimer = useRef(null)

  const active = chats.find((c) => c.id === activeId) ?? null

  // Persist (but not on every streamed token).
  useEffect(() => {
    if (generating) return
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ chats, activeId }))
    } catch {
      /* storage full or blocked */
    }
  }, [chats, activeId, generating])

  const clearTimers = () => {
    clearTimeout(thinkTimer.current)
    clearInterval(streamTimer.current)
    thinkTimer.current = null
    streamTimer.current = null
  }

  const finish = useCallback(() => {
    clearTimers()
    setGenerating(false)
    setChats((cs) =>
      cs.map((c) => ({
        ...c,
        messages: c.messages.map((m) => (m.streaming ? { ...m, streaming: false } : m)),
      })),
    )
  }, [])

  useEffect(() => clearTimers, [])

  const send = useCallback(
    (text) => {
      const content = text.trim()
      if (!content || generating) return

      const userMsg = { id: uid(), role: 'user', content, ts: Date.now() }
      const aiId = uid()
      const aiMsg = { id: aiId, role: 'assistant', content: '', ts: Date.now(), streaming: true }

      let chatId = activeId
      if (!chatId) {
        chatId = uid()
        const chat = { id: chatId, title: titleFrom(content), createdAt: Date.now(), messages: [userMsg, aiMsg] }
        setChats((cs) => [chat, ...cs])
        setActiveId(chatId)
      } else {
        setChats((cs) =>
          cs.map((c) =>
            c.id === chatId
              ? {
                  ...c,
                  title: c.messages.length === 0 ? titleFrom(content) : c.title,
                  messages: [...c.messages, userMsg, aiMsg],
                }
              : c,
          ),
        )
      }
      setGenerating(true)

      // Simulated pipeline: "thinking" pause, then token-by-token streaming.
      const tokens = pickReply(content).split(/(\s+)/)
      let i = 0
      thinkTimer.current = setTimeout(() => {
        streamTimer.current = setInterval(() => {
          const step = 2 + Math.floor(Math.random() * 4)
          const chunk = tokens.slice(i, i + step).join('')
          i += step
          setChats((cs) =>
            cs.map((c) =>
              c.id === chatId
                ? { ...c, messages: c.messages.map((m) => (m.id === aiId ? { ...m, content: m.content + chunk } : m)) }
                : c,
            ),
          )
          if (i >= tokens.length) finish()
        }, 32)
      }, 800)
    },
    [activeId, generating, finish],
  )

  const newChat = useCallback(() => {
    if (generating) return
    if (active && active.messages.length === 0) return
    const chat = { id: uid(), title: 'New conversation', createdAt: Date.now(), messages: [] }
    setChats((cs) => [chat, ...cs])
    setActiveId(chat.id)
  }, [active, generating])

  const selectChat = useCallback(
    (id) => {
      if (generating) return
      setActiveId(id)
    },
    [generating],
  )

  const deleteChat = useCallback(
    (id) => {
      if (generating) return
      const next = chats.filter((c) => c.id !== id)
      setChats(next)
      if (id === activeId) setActiveId(next[0]?.id ?? null)
    },
    [chats, activeId, generating],
  )

  const clearChat = useCallback(() => {
    if (!activeId) return
    finish()
    setChats((cs) => cs.map((c) => (c.id === activeId ? { ...c, messages: [], title: 'New conversation' } : c)))
  }, [activeId, finish])

  return { chats, active, activeId, generating, send, stop: finish, newChat, selectChat, deleteChat, clearChat }
}
