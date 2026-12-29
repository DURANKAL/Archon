import { useCallback, useEffect, useState } from 'react'
import { api, ApiError, UNAUTHORIZED_EVENT } from '../lib/api'

/**
 * Is this browser a paired device?
 *   loading   asking the server
 *   paired    yes (or the server runs with AUTH_REQUIRED=false)
 *   unpaired  no: show the pairing screen
 *   offline   the server could not be reached: retry automatically
 */
export function useAuth() {
  const [state, setState] = useState({ status: 'loading', device: null, error: null })

  const check = useCallback(async () => {
    try {
      const me = await api.me()
      setState({ status: 'paired', device: me.device ?? null, error: null })
      return true
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setState({ status: 'unpaired', device: null, error: null })
      else setState({ status: 'offline', device: null, error: e.message })
      return false
    }
  }, [])

  useEffect(() => {
    check()
  }, [check])

  // Any request answered with 401 (revoked, expired) sends the person back to the pairing screen.
  useEffect(() => {
    const onUnauthorized = () => setState({ status: 'unpaired', device: null, error: null })
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  // While the server is unreachable, try again every few seconds.
  useEffect(() => {
    if (state.status !== 'offline') return undefined
    const t = setInterval(check, 5000)
    return () => clearInterval(t)
  }, [state.status, check])

  return { ...state, check }
}
