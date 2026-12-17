import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createClosure } from '../data/closures'
import type { Trace } from '../data/trace'

export function ClosureForm({ stretch, onDone }: { stretch: Trace; onDone: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [confirmed, setConfirmed] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // Guarded: StrictMode runs this effect twice in development
  useEffect(() => {
    if (!dialogRef.current?.open) dialogRef.current?.showModal()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const data = new FormData(event.currentTarget)
    const reason = String(data.get('reason')).trim()
    const source = String(data.get('source')).trim()
    setBusy(true)
    const failed = await createClosure({
      description: `${stretch.road}: ${reason}. Informa: ${source}`,
      segment: { type: 'LineString', coordinates: stretch.points },
      source,
      confirmed,
    })
    setBusy(false)
    if (failed) return setError(failed) // what was typed stays in the form
    dialogRef.current?.close()
  }

  return (
    <dialog ref={dialogRef} className="incident-form" aria-labelledby="closure-form-title" onClose={onDone}>
      <form onSubmit={submit}>
        <h1 id="closure-form-title">Nuevo corte en la {stretch.road}</h1>
        <p className="incident-form-point">
          Tramo de {(stretch.length / 1000).toLocaleString('es-ES', { maximumFractionDigits: 1 })} km (aproximado)
        </p>
        <label htmlFor="closure-reason">Motivo</label>
        <input id="closure-reason" name="reason" required pattern=".*\S.*" maxLength={300} autoComplete="off" autoFocus />
        <label htmlFor="closure-source">Quién informa</label>
        <input id="closure-source" name="source" required pattern=".*\S.*" maxLength={100} list="closure-sources" />
        <datalist id="closure-sources">
          <option value="Guardia Civil de Tráfico" />
          <option value="Policía Local" />
          <option value="Agente de tráfico en el lugar" />
        </datalist>
        <label htmlFor="closure-status">Estado</label>
        <select
          id="closure-status"
          value={confirmed ? 'confirmed' : 'unverified'}
          onChange={(event) => setConfirmed(event.target.value === 'confirmed')}
        >
          <option value="confirmed">Confirmado por quien informa</option>
          <option value="unverified">Sin comprobar</option>
        </select>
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
