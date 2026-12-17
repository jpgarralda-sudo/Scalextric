// Shapes follow backend/app/calls.py (GET /api/calls)

export type Call = {
  id: number
  code: string // C01-1712-1830 for a test load: the script id is the part before the first "-"
  received_at: string
  text: string // transcript, no audio
  caller_lat: number | null // null: not located
  caller_lon: number | null
  observed_bearing: number | null
  extraction: unknown
  incident_id: number | null
  grouping_reason: string | null
}

// Same window as the server: calls this recent are on the map, older ones only in the history
const RECENT_MS = 24 * 60 * 60 * 1000

export const isRecent = (call: Call, now = Date.now()) => now - Date.parse(call.received_at) <= RECENT_MS

// Madrid time, like the API, whatever the browser's time zone
// Older calls (history) also show the day, so calls from different days can be told apart
export const callTime = (call: Call) =>
  new Date(call.received_at).toLocaleString('es-ES', {
    timeZone: 'Europe/Madrid',
    ...(isRecent(call) ? {} : { day: '2-digit', month: '2-digit', year: 'numeric' }),
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
