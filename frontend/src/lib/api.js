// The one place that talks to the Archon server.
// URLs are relative: in development Vite forwards /api to the backend, in production FastAPI serves
// both the app and the API from one address. The session lives in an HttpOnly cookie that the browser
// sends by itself, so no token ever passes through this code.

export const UNAUTHORIZED_EVENT = 'archon:unauthorized'

export class ApiError extends Error {
  constructor(status, message, retryAfter = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status // 0 = the server could not be reached
    this.retryAfter = retryAfter
  }
}

async function send(path, { method = 'GET', body, signal, headers } = {}) {
  let res
  try {
    res = await fetch(path, {
      method,
      signal,
      credentials: 'same-origin',
      headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...headers },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    throw new ApiError(0, "Can't reach the Archon server. Is it running?")
  }
  if (!res.ok) {
    let detail = ''
    try {
      const j = await res.json()
      if (typeof j?.detail === 'string') detail = j.detail
      else if (Array.isArray(j?.detail)) {
        // FastAPI validation errors (422): a list of {loc, msg}. Show which field and why.
        detail = j.detail
          .map((d) => `${(d.loc ?? []).filter((x) => x !== 'body').join('.') || 'request'}: ${d.msg}`)
          .join('; ')
      }
    } catch {
      /* not JSON */
    }
    // A 401 from any call except the two sign-in checks means this device is no longer paired. Only /auth/pair
    // (a wrong code) and /auth/me (handled by useAuth itself) are exempt; /auth/pairing-codes, /auth/logout
    // and everything else send the person back to the pairing screen.
    if (res.status === 401 && path !== '/api/auth/pair' && path !== '/api/auth/me') window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
    throw new ApiError(res.status, detail || `The server answered with status ${res.status}.`, res.headers.get('Retry-After'))
  }
  return res.status === 204 ? null : res
}

const json = async (path, opts) => {
  const res = await send(path, opts)
  return res ? res.json() : null
}

export const api = {
  // auth
  me: () => json('/api/auth/me'),
  pair: (code, name) => json('/api/auth/pair', { method: 'POST', body: { code, name } }),
  logout: () => json('/api/auth/logout', { method: 'POST' }),
  createPairingCode: () => json('/api/auth/pairing-codes', { method: 'POST' }),
  listDevices: () => json('/api/devices'),
  revokeDevice: (id) => json(`/api/devices/${id}`, { method: 'DELETE' }),
  // conversations
  listConversations: () => json('/api/conversations'),
  createConversation: (title) => json('/api/conversations', { method: 'POST', body: title ? { title } : {} }),
  getConversation: (id) => json(`/api/conversations/${id}`),
  deleteConversation: (id) => json(`/api/conversations/${id}`, { method: 'DELETE' }),
  clearConversation: (id) => json(`/api/conversations/${id}/clear`, { method: 'POST' }),
  // messages
  sendMessage: (conversationId, { clientId, content, mode = 'auto' }) =>
    json(`/api/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: { client_id: clientId, content, mode },
    }),
  getMessage: (id) => json(`/api/messages/${id}`),
  stopMessage: (id) => json(`/api/messages/${id}/stop`, { method: 'POST' }),
  // import of old browser history
  importConversations: (conversations) => json('/api/import/conversations', { method: 'POST', body: { conversations } }),
}

/**
 * Follow one reply. Calls onEvent for each event the server sends:
 *   {snapshot, status}  the text so far (always first)
 *   {token}             more text
 *   {error}, {status}   how it ended
 * Resolves when the server sends [DONE]. Throws if the connection drops before that, so the caller can
 * attach again: the server keeps generating whether or not anyone is listening.
 */
export async function streamMessage(messageId, signal, onEvent) {
  const res = await send(`/api/messages/${messageId}/stream`, { signal, headers: { Accept: 'text/event-stream' } })
  if (!res.body) throw new ApiError(0, 'The server sent no stream.')

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const handle = (block) => {
    for (const line of block.split('\n')) {
      if (!line.startsWith('data:')) continue // ": ping" keep-alives are comments
      const payload = line.slice(5).trim()
      if (payload === '[DONE]') return true
      try {
        onEvent(JSON.parse(payload))
      } catch (e) {
        if (e instanceof SyntaxError) continue // ignore one malformed line rather than lose the reply
        throw e
      }
    }
    return false
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const blocks = buffer.split('\n\n')
      buffer = blocks.pop()
      for (const block of blocks) if (handle(block)) return
    }
    if (buffer.trim() && handle(buffer)) return
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    throw new ApiError(0, 'The connection was interrupted.')
  }
  throw new ApiError(0, 'The connection closed before the reply finished.')
}