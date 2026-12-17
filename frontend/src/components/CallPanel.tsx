import { useState, type FormEvent } from 'react'
import { groupCall, loadCalls, moveCall, useCalls, useCallsError, useShowHistory } from '../data/calls'
import { loadIncidents } from '../data/incidents'
import { callTime, isRecent, type Call } from '../types/calls'
import { incidentTitle, type Incident } from '../types/incidents'

type Props = {
  incidents: Incident[]
  selectedId: number | null
  onSelect: (id: number | null) => void
}

const incidentCode = (id: number) => `INC-${String(id).padStart(4, '0')}`

export function CallPanel({ incidents, selectedId, onSelect }: Props) {
  const calls = useCalls()
  const error = useCallsError()
  const showHistory = useShowHistory()
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const [summary, setSummary] = useState('')

  const pending = calls.filter((call) => call.incident_id === null)

  // Phase B: the AI handles the pending calls one by one, oldest first, as they arrived.
  // One failure does not stop the others: that call stays ungrouped and can be grouped by hand.
  async function analyse() {
    const queue = [...pending].sort((a, b) => Date.parse(a.received_at) - Date.parse(b.received_at))
    let failed = 0
    setSummary('')
    for (const [index, call] of queue.entries()) {
      setProgress({ done: index, total: queue.length })
      if (await groupCall(call.id)) failed++
    }
    setProgress(null)
    const grouped = queue.length - failed
    setSummary(
      `${grouped} ${grouped === 1 ? 'agrupada' : 'agrupadas'}` +
        (failed ? `, ${failed} sin agrupar (la IA no respondió o ya estaban agrupadas).` : '.'),
    )
    await Promise.all([loadCalls(), loadIncidents()])
  }

  return (
    <aside className="calls" aria-labelledby="calls-title">
      <h2 id="calls-title">{showHistory ? 'Llamadas (historial)' : 'Llamadas (últimas 24 h)'}</h2>
      <label className="calls-history">
        <input type="checkbox" checked={showHistory} onChange={(event) => loadCalls(event.target.checked)} />
        Ver historial
      </label>
      <div className="calls-analyse">
        <button type="button" disabled={pending.length === 0 || progress !== null} onClick={analyse}>
          Analizar llamadas ({pending.length} {pending.length === 1 ? 'pendiente' : 'pendientes'})
        </button>
        {progress && (
          <>
            <label htmlFor="calls-progress">
              Analizando {progress.done + 1} de {progress.total}…
            </label>
            <progress id="calls-progress" max={progress.total} value={progress.done} />
          </>
        )}
        <p role="status">{summary}</p>
      </div>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      {calls.length === 0 ? (
        <p className="calls-empty">{showHistory ? 'No hay llamadas.' : 'No hay llamadas en las últimas 24 horas.'}</p>
      ) : (
        <ul className="calls-list">
          {calls.map((call) => (
            <li key={call.id}>
              <button
                type="button"
                aria-pressed={call.id === selectedId}
                onClick={() => onSelect(call.id === selectedId ? null : call.id)}
              >
                <span className="calls-meta">
                  <strong>{call.code}</strong> · {callTime(call)}
                  {call.caller_lat === null && ' · Sin situar'}
                  {!isRecent(call) && ' · Fuera del mapa (más de 24 h)'}
                </span>
                <q>{call.text}</q>
                <span className="calls-group">
                  {call.incident_id === null ? 'Sin agrupar' : incidentCode(call.incident_id)}
                  {call.grouping_reason && ` · ${call.grouping_reason}`}
                </span>
              </button>
              {call.id === selectedId && <MoveCall call={call} incidents={incidents} />}
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}

// Grouping by hand: works even when the AI fails or is wrong
function MoveCall({ call, incidents }: { call: Call; incidents: Incident[] }) {
  const [moveError, setMoveError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const open = incidents.filter((incident) => !incident.closed_at)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const target = String(data.get('incident'))
    setBusy(true)
    const failure = await moveCall(call.id, target === '' ? null : Number(target), String(data.get('reason')))
    setBusy(false)
    setMoveError(failure)
    if (!failure) await Promise.all([loadCalls(), loadIncidents()])
  }

  return (
    <form className="calls-move" aria-label={`Mover la llamada ${call.code}`} onSubmit={submit}>
      <label>
        Mover a
        <select name="incident" defaultValue={call.incident_id ?? ''}>
          <option value="">Sin agrupar</option>
          {open.map((incident) => (
            <option key={incident.id} value={incident.id}>
              {incident.code} · {incidentTitle(incident)} · {incident.municipality ?? 'Sin municipio'}
            </option>
          ))}
        </select>
      </label>
      <label>
        Motivo (opcional)
        <input name="reason" maxLength={500} autoComplete="off" />
      </label>
      <button type="submit" disabled={busy}>
        Mover
      </button>
      {moveError && (
        <p className="fleet-error" role="alert">
          {moveError}
        </p>
      )}
    </form>
  )
}
