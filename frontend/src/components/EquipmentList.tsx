import { useEffect, useState } from 'react'
import { loadEquipment, moveEquipment, useEquipment } from '../data/equipment'
import type { Equipment } from '../types/inventory'

function MovementForm({ item, busy }: { item: Equipment; busy: boolean }) {
  const [quantity, setQuantity] = useState('')
  const [reason, setReason] = useState('')

  return (
    <form
      className="movement"
      onSubmit={async (event) => {
        event.preventDefault()
        // The button that was pressed says the direction
        const out = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'out'
        const units = Number(quantity)
        if (await moveEquipment(item.id, out ? -units : units, reason)) {
          setQuantity('')
          setReason('')
        }
      }}
    >
      <input
        type="number"
        required
        min={1}
        max={100000}
        step={1}
        placeholder="Unidades"
        aria-label={`Unidades de ${item.type}`}
        value={quantity}
        onChange={(event) => setQuantity(event.target.value)}
      />
      <input
        type="text"
        maxLength={500}
        placeholder="Motivo (opcional)"
        aria-label={`Motivo del movimiento de ${item.type}`}
        value={reason}
        onChange={(event) => setReason(event.target.value)}
      />
      <button type="submit" value="out" className="send" disabled={busy}>
        Registrar salida
      </button>
      <button type="submit" value="in" disabled={busy}>
        Registrar entrada
      </button>
    </form>
  )
}

export function EquipmentList() {
  const { items, loaded, error, errorId, pending } = useEquipment()

  useEffect(() => {
    loadEquipment()
  }, [])

  const low = items.filter((item) => item.below_minimum).length
  const locations = [...new Set(items.map((item) => item.location))]

  return (
    <section className="fleet stock" aria-labelledby="stock-title">
      <h2 id="stock-title">Material</h2>
      {error && errorId === null && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      {loaded && (
        <div className="fleet-bar">
          <p aria-live="polite">
            <strong>{low}</strong> de {items.length} materiales por debajo del mínimo
          </p>
        </div>
      )}
      {loaded && items.length === 0 && <p className="fleet-note">No hay material registrado.</p>}

      {locations.map((location) => (
        <div key={location}>
          <h3>{location}</h3>
          <ul>
            {items
              .filter((item) => item.location === location)
              .map((item) => (
                <li key={item.id} data-low={item.below_minimum}>
                  <div className="fleet-name">
                    <strong>{item.type}</strong>
                  </div>
                  <span>
                    {item.available_quantity} de {item.total_quantity} disponibles (mínimo{' '}
                    {item.min_recommended})
                  </span>
                  {item.below_minimum && <span className="blocked">Aviso: bajo mínimo</span>}
                  {item.check_due_date && (
                    <span className="fleet-data">
                      Revisión: {new Date(`${item.check_due_date}T00:00`).toLocaleDateString('es-ES')}
                    </span>
                  )}
                  <MovementForm item={item} busy={pending.has(item.id)} />
                  {error && errorId === item.id && (
                    <p className="fleet-error" role="alert">
                      {error}
                    </p>
                  )}
                </li>
              ))}
          </ul>
        </div>
      ))}
    </section>
  )
}
