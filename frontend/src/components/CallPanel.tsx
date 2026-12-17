import { loadCalls, useCalls, useCallsError, useShowHistory } from '../data/calls'
import { callTime, isRecent } from '../types/calls'

type Props = {
  selectedId: number | null
  onSelect: (id: number | null) => void
}

export function CallPanel({ selectedId, onSelect }: Props) {
  const calls = useCalls()
  const error = useCallsError()
  const showHistory = useShowHistory()

  return (
    <aside className="calls" aria-labelledby="calls-title">
      <h2 id="calls-title">{showHistory ? 'Llamadas (historial)' : 'Llamadas (últimas 24 h)'}</h2>
      <label className="calls-history">
        <input type="checkbox" checked={showHistory} onChange={(event) => loadCalls(event.target.checked)} />
        Ver historial
      </label>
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
              </button>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
