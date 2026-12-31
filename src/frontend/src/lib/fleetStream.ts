import { getAuthToken } from './api'
import type { FleetOverview } from './apiTypes'

/**
 * A minimal SignalR JSON-protocol client for the fleet hub.
 *
 * The server only ever pushes (`fleet` messages carrying the same FleetOverview the REST endpoint
 * returns), so the whole protocol surface this client needs is: send the handshake, split records on
 * the 0x1e separator, and read `type: 1` invocations. Implementing it here instead of pulling
 * `@microsoft/signalr` keeps the bundle and the lockfile untouched and — more importantly — the
 * reconnect/backoff policy visible in one place.
 *
 * Frame shape (SignalR JSON hub protocol):
 *   client → server: {"protocol":"json","version":1} + RS
 *   server → client: {} + RS (handshake ack), then {"type":1,"target":"fleet","arguments":[snapshot]}
 *   pings arrive as {"type":6} and need no answer.
 */

export type FleetStreamState = 'connecting' | 'live' | 'down'

const RECORD_SEPARATOR = '\u001e'
const MAX_BACKOFF_MS = 15_000

export type FleetStreamHandlers = {
  onSnapshot: (snapshot: FleetOverview) => void
  onState: (state: FleetStreamState) => void
}

/**
 * Opens the hub socket and keeps it open. Returns a closer. Reconnects with exponential backoff
 * while the page is mounted; the caller keeps polling until `onState('live')` fires.
 */
export function openFleetStream(handlers: FleetStreamHandlers): () => void {
  let socket: WebSocket | null = null
  let closedByCaller = false
  let attempt = 0
  let retryTimer: number | null = null

  const connect = () => {
    const token = getAuthToken()
    if (!token) {
      handlers.onState('down')
      return
    }

    const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const url = `${scheme}://${window.location.host}/hubs/fleet?access_token=${encodeURIComponent(token)}`

    handlers.onState('connecting')

    let buffer = ''
    let handshakeDone = false

    const ws = new WebSocket(url)
    socket = ws

    ws.onopen = () => {
      ws.send(JSON.stringify({ protocol: 'json', version: 1 }) + RECORD_SEPARATOR)
    }

    ws.onmessage = (event) => {
      if (typeof event.data !== 'string') return
      buffer += event.data

      let index: number
      while ((index = buffer.indexOf(RECORD_SEPARATOR)) >= 0) {
        const frame = buffer.slice(0, index)
        buffer = buffer.slice(index + 1)
        if (!frame) continue

        try {
          const message = JSON.parse(frame) as {
            type?: number
            target?: string
            arguments?: unknown[]
          }

          if (!handshakeDone) {
            handshakeDone = true
            attempt = 0
            handlers.onState('live')
            continue
          }

          if (message.type === 1 && message.target === 'fleet' && Array.isArray(message.arguments)) {
            const snapshot = message.arguments[0]
            if (snapshot && typeof snapshot === 'object') {
              handlers.onSnapshot(snapshot as FleetOverview)
            }
          }
        } catch {
          // One malformed frame is dropped, not fatal: the next frame carries a full snapshot.
        }
      }
    }

    ws.onclose = () => {
      if (socket === ws) socket = null
      handlers.onState('down')
      if (closedByCaller) return

      attempt += 1
      const delay = Math.min(MAX_BACKOFF_MS, 500 * 2 ** Math.min(attempt, 5))
      retryTimer = window.setTimeout(connect, delay)
    }

    ws.onerror = () => {
      // The close event that follows owns the reconnect.
    }
  }

  connect()

  return () => {
    closedByCaller = true
    if (retryTimer != null) window.clearTimeout(retryTimer)
    socket?.close()
  }
}
