import { useClosures } from '../data/closures'
import { VERIFICATION_LABELS } from '../types/incidents'

// Also lists the closures without a segment, which the map cannot draw
export function ClosurePanel({ onNew, tracing }: { onNew: () => void; tracing: boolean }) {
  const { closures, error } = useClosures()

  return (
    <section className="closures" aria-labelledby="closures-title">
      <h2 id="closures-title">Cortes de carretera</h2>
      <div className="row-actions">
        <button type="button" onClick={onNew} disabled={tracing}>
          Nuevo corte
        </button>
      </div>
      <p className="closures-key">
        En el mapa: línea discontinua, sin comprobar; continua, confirmado; punteada, descartado.
      </p>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      {closures.length === 0 && !error && <p className="closures-key">No hay cortes registrados.</p>}
      <ul>
        {closures.map((closure) => (
          <li key={closure.id} data-state={closure.verification_status}>
            <strong>{VERIFICATION_LABELS[closure.verification_status]}</strong>
            <span>{closure.description}</span>
            {closure.verification_status === 'confirmed' && (
              <span className="closures-key">Fuente: {closure.verification_source}</span>
            )}
            {!closure.segment && <span className="closures-key">Sin tramo: no se ve en el mapa.</span>}
          </li>
        ))}
      </ul>
    </section>
  )
}
