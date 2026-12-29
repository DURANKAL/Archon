// Brings chats saved by the old, browser-only version of Archon onto the server.
// The old data stays in this browser untouched; the server skips chats it already has,
// so running the import twice is harmless.
import { api } from './api'

const CHATS_KEY = 'archon.chats.v1'
const DONE_KEY = 'archon.import.done'
const SKIP_KEY = 'archon.import.skipped'
const BATCH = 10

const read = (k) => {
  try {
    return localStorage.getItem(k)
  } catch {
    return null
  }
}
const write = (k, v) => {
  try {
    localStorage.setItem(k, v)
  } catch {
    /* storage unavailable */
  }
}

export function readLocalChats() {
  try {
    const raw = read(CHATS_KEY)
    if (!raw) return []
    const chats = JSON.parse(raw)?.chats
    return Array.isArray(chats) ? chats.filter((c) => Array.isArray(c?.messages) && c.messages.length > 0) : []
  } catch {
    return []
  }
}

export const importAlreadyHandled = () => Boolean(read(DONE_KEY) || read(SKIP_KEY))
export const skipImport = () => write(SKIP_KEY, new Date().toISOString())

const isErrorReply = (m) => m.role === 'assistant' && (Boolean(m.error) || String(m.content ?? '').trimStart().startsWith('**Error:**'))

/** Sends the old chats in small batches. onProgress(doneChats, totalChats). Resolves with the totals. */
export async function importLocalChats(onProgress) {
  const chats = readLocalChats().map((c) => ({
    id: c.id != null ? String(c.id) : null,
    title: typeof c.title === 'string' ? c.title : null,
    created_at: c.createdAt ?? null,
    messages: c.messages
      .filter((m) => m && (m.role === 'user' || m.role === 'assistant'))
      .map((m) => ({
        id: m.id != null ? String(m.id) : null,
        role: m.role,
        content: String(m.content ?? '').slice(0, 200_000),
        ts: m.ts ?? null,
        error: isErrorReply(m),
      })),
  }))

  const total = { imported: 0, skipped: 0, messages: 0 }
  for (let i = 0; i < chats.length; i += BATCH) {
    const r = await api.importConversations(chats.slice(i, i + BATCH))
    total.imported += r.imported
    total.skipped += r.skipped
    total.messages += r.messages
    onProgress?.(Math.min(i + BATCH, chats.length), chats.length)
  }
  write(DONE_KEY, new Date().toISOString())
  return total
}
