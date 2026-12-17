import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createIncident } from '../data/incidents'
import { useReference } from '../data/reference'
import { EVENT_TYPE_LABELS, type EventType, type Incident } from '../types/incidents'

type Props = {
  point: { lat: number; lon: number } // where the person clicked: the only source of coordinates
  onDone: (created: Incident | null) => void
}

export function IncidentForm({ point, onDone }: Props) {
  const { municipalities } = useReference()
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [type, setType] = useState<EventType>('generic')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const created = useRef<Incident | null>(null)

  // Nearest town to the click; plain degrees are enough at the scale of one comarca
  const nearest = municipalities.reduce<(typeof municipalities)[number] | null>(
    (best, town) =>
      !best || (town.lat - point.lat) ** 2 + (town.lon - point.lon) ** 2 < (best.lat - point.lat) ** 2 + (best.lon - point.lon) ** 2
        ? town
        : best,
    null,
  )

  // Guarded: StrictMode runs this effect twice in development
  useEffect(() => {
    if (!dialogRef.current?.open) dialogRef.current?.showModal()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const data = new FormData(event.currentTarget)
    const text = (name: string) => String(data.get(name) ?? '').trim() || undefined
    setBusy(true)
    const result = await createIncident({
      event_type: type,
      custom_type: type === 'other' ? text('custom_type') : undefined,
      municipality: String(data.get('municipality')),
      description: text('description'),
      lat: point.lat,
      lon: point.lon,
    })
    setBusy(false)
    if (typeof result === 'string') return setError(result) // what was typed stays in the form
    created.current = result
    dialogRef.current?.close()
  }

  return (
    <dialog
      ref={dialogRef}
      className="incident-form"
      aria-labelledby="incident-form-title"
      onClose={() => onDone(created.current)}
    >
      <form onSubmit={submit}>
        <h1 id="incident-form-title">Nuevo incidente</h1>
        <label htmlFor="incident-type">Tipo</label>
        <select id="incident-type" value={type} onChange={(event) => setType(event.target.value as EventType)} autoFocus>
          {(Object.keys(EVENT_TYPE_LABELS) as EventType[]).map((key) => (
            <option key={key} value={key}>
              {EVENT_TYPE_LABELS[key]}
            </option>
          ))}
        </select>
        {type === 'other' && (
          <>
            <label htmlFor="incident-custom-type">¿Qué tipo?</label>
            <input id="incident-custom-type" name="custom_type" required pattern=".*\S.*" maxLength={60} autoComplete="off" />
          </>
        )}
        <label htmlFor="incident-municipality">Municipio</label>
        <select id="incident-municipality" name="municipality" defaultValue={nearest?.name} required>
          {municipalities.map((town) => (
            <option key={town.ine_code} value={town.name}>
              {town.name}
            </option>
          ))}
        </select>
        <label htmlFor="incident-description">Descripción (opcional)</label>
        <textarea id="incident-description" name="description" maxLength={500} rows={3} />
        <p className="incident-form-point">
          Punto: {point.lat.toFixed(5)}, {point.lon.toFixed(5)}
        </p>
        {error && (
          <p className="fleet-error" role="alert">
            {error}
          </p>
        )}
        <div className="row-actions">
          <button type="button" onClick={() => dialogRef.current?.close()}>
            Cancelar
          </button>
          <button type="submit" disabled={busy}>
            Guardar
          </button>
        </div>
      </form>
    </dialog>
  )
}
