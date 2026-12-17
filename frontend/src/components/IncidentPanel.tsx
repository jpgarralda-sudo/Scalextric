import { useRef, useState, type FormEvent } from 'react'
import { useCalls } from '../data/calls'
import {
  closeIncident,
  loadIncidents,
  reopenIncident,
  useIncidents,
  useIncidentsError,
  useShowClosed,
  verifyIncident,
} from '../data/incidents'
import {
  EVENT_TYPE_LABELS,
  incidentTitle,
  VERIFICATION_LABELS,
  type Incident,
  type Verification,
} from '../types/incidents'
import { useAssignments } from '../data/vehicles'
import { IncidentVehicles } from './IncidentVehicles'

type Action = Verification | 'close' | 'reopen'

// Title, field label and button of each action's dialog
const ACTIONS: Record<Action, { title: string; field: string; button: string }> = {
  confirmed: { title: 'Confirmar', field: 'Fuente (quién lo ha visto o comprobado)', button: 'Confirmar' },
  dismissed: { title: 'Descartar', field: 'Motivo', button: 'Descartar' },
  unverified: { title: 'Volver a sin comprobar', field: 'Motivo', button: 'Volver a sin comprobar' },
  close: { title: 'Cerrar', field: 'Motivo del cierre', button: 'Cerrar incidente' },
  reopen: { title: 'Reabrir', field: 'Motivo', button: 'Reabrir' },
}

const VERIFICATIONS: Verification[] = ['confirmed', 'dismissed', 'unverified']

const when = (iso: string) => new Date(iso).toLocaleString('es-ES', { dateStyle: 'short', timeStyle: 'short' })

const stateText = (incident: Incident) =>
  incident.closed_at ? `Cerrado · ${VERIFICATION_LABELS[incident.verification_status]}` : VERIFICATION_LABELS[incident.verification_status]

function run(action: Action, id: number, text: string) {
  if (action === 'close') return closeIncident(id, text)
  if (action === 'reopen') return reopenIncident(id, text)
  return verifyIncident(id, action, text)
}

type Props = {
  selectedId: number | null
  onSelect: (id: number | null) => void
  onNew: () => void
  placing: boolean
  onNewClosure: () => void
  tracing: boolean
}

export function IncidentPanel({ selectedId, onSelect, onNew, placing, onNewClosure, tracing }: Props) {
  const incidents = useIncidents()
  const calls = useCalls()
  const error = useIncidentsError()
  const showClosed = useShowClosed()
  const selected = incidents.find((incident) => incident.id === selectedId) ?? null
  const deployed = useAssignments().filter((item) => item.incident_id === selectedId).length

  const dialogRef = useRef<HTMLDialogElement>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const [action, setAction] = useState<Action | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function open(next: Action) {
    setAction(next)
    setActionError(null)
    formRef.current?.reset() // a source typed for another action must not become this one's reason
    dialogRef.current?.showModal()
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selected || !action || busy) return
    const form = event.currentTarget
    setBusy(true)
    const failure = await run(action, selected.id, String(new FormData(form).get('text')))
    setBusy(false)
    if (failure) return setActionError(failure) // stays open so the person sees why
    form.reset()
    dialogRef.current?.close()
  }

  return (
    <aside className="incidents" aria-labelledby="incidents-title">
      <div className="incidents-head">
        <h2 id="incidents-title">Incidentes</h2>
        <div className="incidents-actions">
          <button type="button" className="primary" onClick={onNew} disabled={placing}>
            Nuevo incidente
          </button>
          <button type="button" onClick={onNewClosure} disabled={tracing}>
            Nuevo corte
          </button>
        </div>
      </div>
      <label className="incidents-closed">
        <input type="checkbox" checked={showClosed} onChange={(event) => loadIncidents(event.target.checked)} />
        Ver cerrados
      </label>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}

      {incidents.length === 0 ? (
        <p className="incidents-empty">{showClosed ? 'No hay incidentes.' : 'No hay incidentes abiertos.'}</p>
      ) : (
        <ul className="incidents-list">
          {incidents.map((incident) => (
            <li key={incident.id}>
              <button
                type="button"
                aria-pressed={incident.id === selectedId}
                data-state={incident.closed_at ? 'closed' : incident.verification_status}
                onClick={() => onSelect(incident.id === selectedId ? null : incident.id)}
              >
                <strong>{incident.code}</strong> {incidentTitle(incident)}
                <span>
                  {incident.municipality ?? 'Sin municipio'}
                  {incident.lat === null && ' · Sin situar'} · {stateText(incident)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {selected && (
        <section className="incident-detail" aria-labelledby="incident-detail-title">
          <h3 id="incident-detail-title">
            {selected.code} · {incidentTitle(selected)}
          </h3>
          <dl>
            <dt>Tipo</dt>
            <dd>
              {EVENT_TYPE_LABELS[selected.event_type]}
              {selected.origin === 'ai' && ' (propuesto por IA)'}
            </dd>
            <dt>Municipio</dt>
            <dd>{selected.municipality ?? 'Sin municipio'}</dd>
            {selected.origin === 'ai' && (
              <>
                <dt>Posición</dt>
                <dd>
                  {selected.lat === null
                    ? 'Sin situar'
                    : `Estimada a partir de ${calls.filter((call) => call.incident_id === selected.id).length} llamadas` +
                      (selected.radius_m ? ` (zona de unos ${Math.round(selected.radius_m)} m de radio)` : ' (punto)')}
                </dd>
              </>
            )}
            {selected.description && (
              <>
                <dt>Descripción</dt>
                <dd>{selected.description}</dd>
              </>
            )}
            <dt>Estado</dt>
            <dd>
              {VERIFICATION_LABELS[selected.verification_status]}
              {selected.verification_source && ` (fuente: ${selected.verification_source})`}
            </dd>
            <dt>Creado</dt>
            <dd>
              {selected.created_by ?? 'Desconocido'}, {when(selected.created_at)}
            </dd>
            {selected.closed_at && (
              <>
                <dt>Cerrado</dt>
                <dd>
                  {selected.closed_by}, {when(selected.closed_at)}: {selected.closure_reason}
                </dd>
              </>
            )}
          </dl>
          <IncidentVehicles key={selected.id} incident={selected} />
          <div className="row-actions">
            {!selected.closed_at &&
              VERIFICATIONS.filter((status) => status !== selected.verification_status).map((status) => (
                <button key={status} type="button" onClick={() => open(status)}>
                  {ACTIONS[status].button}
                </button>
              ))}
            <button type="button" onClick={() => open(selected.closed_at ? 'reopen' : 'close')}>
              {selected.closed_at ? 'Reabrir' : 'Cerrar incidente'}
            </button>
          </div>
        </section>
      )}

      <dialog ref={dialogRef} aria-labelledby="incident-action-title" onClose={() => setAction(null)}>
        <form ref={formRef} onSubmit={submit}>
          <h1 id="incident-action-title">
            {action && selected && `${ACTIONS[action].title} ${selected.code}`}
          </h1>
          {action === 'close' && deployed > 0 && (
            <p>Al cerrar se liberarán sus medios asignados ({deployed}) y quedarán disponibles.</p>
          )}
          <label htmlFor="incident-action-text">{action && ACTIONS[action].field}</label>
          <input id="incident-action-text" name="text" required pattern=".*\S.*" maxLength={500} autoComplete="off" autoFocus />
          {actionError && (
            <p className="fleet-error" role="alert">
              {actionError}
            </p>
          )}
          <div className="row-actions">
            <button type="button" onClick={() => dialogRef.current?.close()}>
              Cancelar
            </button>
            <button type="submit" className="primary" disabled={busy}>
              {action && ACTIONS[action].button}
            </button>
          </div>
        </form>
      </dialog>
    </aside>
  )
}
