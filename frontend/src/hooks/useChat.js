import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError, streamMessage } from '../lib/api'

// Conversations and replies live on the server. This hook only shows them: it loads a conversation,
// sends messages, and follows a reply while it streams. A reply keeps running on the server when the
// connection drops or the tab closes, so coming back simply attaches to it again.

const ACTIVE_KEY = 'archon.active' // which conversation this browser had open (a display preference only)
const NEW_CHAT = 'new' // saved when the person was on an empty "New conversation" screen (never a real id)
const MAX_FOLLOW_RETRIES = 8
const DEFAULT_TITLE = 'New conversation'
const MAX_MESSAGE_CHARS = 8000 // must match MAX_USER_MESSAGE_CHARS in backend schemas.py

const newId = () =>
  globalThis.crypto?.randomUUID?.() ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`

const sleep = (ms, signal) =>
  new Promise((resolve) => {
    const t = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => (clearTimeout(t), resolve()), { once: true })
  })

const store = {
  get: () => {
    try {
      return localStorage.getItem(ACTIVE_KEY)
    } catch {
      return null
    }
  },
  set: (id) => {
    try {
      if (id) localStorage.setItem(ACTIVE_KEY, id)
      else localStorage.removeItem(ACTIVE_KEY)
    } catch {
      /* storage unavailable */
    }
  },
}

// Server message -> what the existing components draw.
function toUi(m) {
  const failed = m.status === 'error'
  const reason = m.error || 'Something went wrong while generating the reply.'
  return {
    id: m.id,
    role: m.role,
    content: failed ? (m.content ? `${m.content}\n\n**Error:** ${reason}` : `**Error:** ${reason}`) : m.content,
    streaming: m.status === 'streaming',
    stopped: m.status === 'stopped',
    error: failed,
    // Local placeholders swap to server ids when the POST returns; uiKey keeps the React key stable
    // so the bubble is not remounted (which would replay its entrance animation).
    key: m.uiKey ?? m.id,
  }
}

export function useChat() {
  const [convs, setConvs] = useState([])
  const [activeId, setActiveId] = useState(null)
  const [msgs, setMsgs] = useState([]) // server-shaped messages of the open conversation (plus local placeholders)
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState(null)
  // The conversation this browser had open last time. Read once, before any effect can overwrite it.
  const [initialActive] = useState(store.get)

  const followRef = useRef(null) // { id, controller }: the reply we are attached to
  const activeRef = useRef(null)
  const msgsRef = useRef([])
  const loadSeq = useRef(0)
  const pendingStop = useRef(false) // Stop pressed before the send POST returned
  const bootFailed = useRef(false) // the first list request failed: do not overwrite the saved choice
  activeRef.current = activeId
  msgsRef.current = msgs

  const generating = msgs.some((m) => m.status === 'streaming')

  const fail = useCallback((e) => {
    if (e instanceof ApiError && e.status === 401) return // the pairing screen takes over
    if (e?.name === 'AbortError') return
    setNotice(e?.message || 'Something went wrong.')
  }, [])

  const refreshList = useCallback(async () => {
    try {
      const list = await api.listConversations()
      setConvs(list)
      return list
    } catch (e) {
      fail(e)
      return null
    }
  }, [fail])

  const stopFollowing = useCallback(() => {
    followRef.current?.controller.abort()
    followRef.current = null
  }, [])

  const patch = useCallback((id, fn) => setMsgs((ms) => ms.map((m) => (m.id === id ? fn(m) : m))), [])

  // Attach to a reply that is streaming. Reconnects if the connection drops; the first event after
  // every (re)connect is the full text so far, so nothing is lost or doubled.
  const follow = useCallback(
    (messageId) => {
      if (followRef.current?.id === messageId) return
      stopFollowing()
      const controller = new AbortController()
      const { signal } = controller
      followRef.current = { id: messageId, controller }

      const onEvent = (ev) => {
        if (ev.snapshot !== undefined) patch(messageId, (m) => ({ ...m, content: ev.snapshot, status: ev.status ?? m.status }))
        else if (ev.token) patch(messageId, (m) => ({ ...m, content: m.content + ev.token }))
        else if (ev.error) patch(messageId, (m) => ({ ...m, error: ev.error }))
        else if (ev.status) patch(messageId, (m) => ({ ...m, status: ev.status }))
      }

      ;(async () => {
        let attempt = 0
        let finished = false
        while (!signal.aborted) {
          try {
            await streamMessage(messageId, signal, onEvent)
            finished = true
            break
          } catch (e) {
            if (signal.aborted || e?.name === 'AbortError') return
            if (e instanceof ApiError && e.status >= 400 && e.status < 500) break // gone or not allowed: do not retry
            attempt += 1
            if (attempt > MAX_FOLLOW_RETRIES) {
              setNotice('Lost the connection to the server. Archon will reconnect when it is back.')
              break
            }
            await sleep(Math.min(800 * attempt, 5000), signal)
          }
        }
        if (signal.aborted) return
        // Whatever happened, the server's copy is the truth.
        try {
          const m = await api.getMessage(messageId)
          if (!signal.aborted) setMsgs((ms) => ms.map((x) => (x.id === m.id ? { ...x, ...m } : x)))
        } catch (e) {
          if (!finished) fail(e)
        }
        if (followRef.current?.controller === controller) followRef.current = null
        refreshList()
      })()
    },
    [fail, patch, refreshList, stopFollowing],
  )

  const load = useCallback(
    async (id) => {
      const seq = ++loadSeq.current
      setLoading(true)
      try {
        const conv = await api.getConversation(id)
        if (seq !== loadSeq.current) return
        setMsgs(conv.messages)
        const live = conv.messages.find((m) => m.role === 'assistant' && m.status === 'streaming')
        if (live) follow(live.id)
      } catch (e) {
        if (seq !== loadSeq.current) return
        if (e instanceof ApiError && e.status === 404) {
          // deleted on another device
          setActiveId(null)
          setMsgs([])
          refreshList()
        } else fail(e)
      } finally {
        if (seq === loadSeq.current) setLoading(false)
      }
    },
    [fail, follow, refreshList],
  )

  // First load: the list, then the conversation this browser had open (or the newest).
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      const list = await refreshList()
      if (cancelled) return
      if (!list) bootFailed.current = true
      // Empty list, or the person had left a New conversation screen open: stay on the empty screen.
      if (!list?.length || initialActive === NEW_CHAT) return setLoading(false)
      const id = list.some((c) => c.id === initialActive) ? initialActive : list[0].id
      setActiveId(id)
      load(id)
    })()
    return () => {
      cancelled = true
    }
  }, [refreshList, load, initialActive])

  // Remember the open conversation. Not while the first load is still running with nothing selected,
  // otherwise the saved id would be wiped before it could be restored.
  useEffect(() => {
    if (activeId) bootFailed.current = false
    if (!activeId && (loading || bootFailed.current)) return
    store.set(activeId ?? NEW_CHAT)
  }, [activeId, loading])
  useEffect(() => stopFollowing, [stopFollowing])

  // Coming back to the tab (or the network returning): refresh the list and re-attach. A phone can
  // freeze a stream in the background without any error, so an existing attachment is restarted.
  useEffect(() => {
    const resync = () => {
      if (document.visibilityState === 'hidden') return
      refreshList()
      const id = activeRef.current
      if (!id || msgsRef.current.some((m) => m.local)) return
      const following = followRef.current?.id
      if (following) {
        stopFollowing()
        follow(following)
      } else load(id)
    }
    document.addEventListener('visibilitychange', resync)
    window.addEventListener('online', resync)
    return () => {
      document.removeEventListener('visibilitychange', resync)
      window.removeEventListener('online', resync)
    }
  }, [follow, load, refreshList, stopFollowing])

  const send = useCallback(
    async (text) => {
      const content = text.trim()
      if (!content || generating) return undefined
      if (content.length > MAX_MESSAGE_CHARS) {
        // The server would answer 422. Say so up front and keep the text in the composer.
        setNotice(`That message is ${content.length.toLocaleString()} characters; the limit is ${MAX_MESSAGE_CHARS.toLocaleString()}. Shorten it or split it into parts.`)
        return false
      }
      setNotice(null)
      pendingStop.current = false

      const clientId = newId()
      const userLocal = { id: `local-u-${clientId}`, role: 'user', content, status: 'complete', local: true }
      const aiLocal = { id: `local-a-${clientId}`, role: 'assistant', content: '', status: 'streaming', local: true }
      setMsgs((ms) => [...ms.filter((m) => !m.failedLocal), userLocal, aiLocal])

      try {
        let cid = activeId
        if (!cid) {
          const conv = await api.createConversation()
          cid = conv.id
          setActiveId(cid)
          setConvs((cs) => [conv, ...cs])
        }
        // client_id makes a retried request return the same messages instead of creating new ones.
        const res = await api.sendMessage(cid, { clientId, content })
        setMsgs((ms) =>
          ms.map((m) =>
            m.id === userLocal.id
              ? { ...res.user_message, uiKey: userLocal.id }
              : m.id === aiLocal.id
                ? { ...res.assistant_message, uiKey: aiLocal.id }
                : m,
          ),
        )
        follow(res.assistant_message.id)
        refreshList() // picks up the title the server made from this first message
        if (pendingStop.current) {
          // Stop was pressed while the POST was still in flight: apply it now that there is a real id.
          pendingStop.current = false
          try {
            const m = await api.stopMessage(res.assistant_message.id)
            setMsgs((ms) => ms.map((x) => (x.id === m.id ? { ...x, ...m } : x)))
          } catch (e) {
            fail(e)
          }
        }
        return true
      } catch (e) {
        pendingStop.current = false
        if (e instanceof ApiError && e.status === 401) return false
        const reason = e instanceof ApiError ? e.message : 'The message could not be sent.'
        setMsgs((ms) =>
          ms.map((m) =>
            m.id === aiLocal.id ? { ...m, status: 'error', error: reason, failedLocal: true } : m.id === userLocal.id ? { ...m, failedLocal: true } : m,
          ),
        )
        return false // lets the composer put the text back
      }
    },
    [activeId, fail, follow, generating, refreshList],
  )

  const stop = useCallback(async () => {
    const live = [...msgsRef.current].reverse().find((m) => m.status === 'streaming' && !m.local)
    if (!live) {
      // Only the local placeholder exists so far (the send POST is still running): remember the request.
      if (msgsRef.current.some((m) => m.status === 'streaming' && m.local)) pendingStop.current = true
      return
    }
    try {
      const m = await api.stopMessage(live.id)
      setMsgs((ms) => ms.map((x) => (x.id === m.id ? { ...x, ...m } : x)))
    } catch (e) {
      fail(e)
    }
  }, [fail])

  const newChat = useCallback(() => {
    // Nothing is created on the server until the first message is sent, so no empty conversations pile up.
    stopFollowing()
    loadSeq.current += 1
    setNotice(null)
    setLoading(false)
    setActiveId(null)
    setMsgs([])
  }, [stopFollowing])

  const selectChat = useCallback(
    (id) => {
      if (id === activeRef.current) return
      stopFollowing() // the reply keeps running on the server
      setNotice(null)
      setActiveId(id)
      setMsgs([])
      load(id)
    },
    [load, stopFollowing],
  )

  const deleteChat = useCallback(
    async (id) => {
      try {
        await api.deleteConversation(id)
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 404)) return fail(e)
      }
      const rest = convs.filter((c) => c.id !== id)
      setConvs(rest)
      if (id === activeRef.current) {
        if (rest[0]) selectChat(rest[0].id)
        else newChat()
      }
    },
    [convs, fail, newChat, selectChat],
  )

  const clearChat = useCallback(async () => {
    const id = activeRef.current
    if (!id) return
    stopFollowing()
    try {
      await api.clearConversation(id)
      setMsgs([])
      refreshList()
    } catch (e) {
      fail(e)
    }
  }, [fail, refreshList, stopFollowing])

  const active = useMemo(
    () => ({
      id: activeId,
      title: convs.find((c) => c.id === activeId)?.title ?? DEFAULT_TITLE,
      messages: msgs.map(toUi),
    }),
    [activeId, convs, msgs],
  )

  return {
    chats: convs,
    active,
    activeId,
    generating,
    loading,
    notice,
    dismissNotice: () => setNotice(null),
    send,
    stop,
    newChat,
    selectChat,
    deleteChat,
    clearChat,
    reload: refreshList,
  }
}