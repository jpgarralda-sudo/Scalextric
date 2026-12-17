import { useState } from 'react'
import { assignVehicle, isFree, releaseAssignment, useAssignments, usePendingVehicles, useVehicles, useVehiclesError } from '../data/vehicles'
import type { Incident } from '../types/incidents'
import { STATUS_LABELS } from '../types/inventory'

// Vehicles of one incident, inside its detail: see them, release them, send another
export function IncidentVehicles({ incident }: { incident: Incident }) {
  const vehicles = useVehicles()
  const assignments = useAssignments().filter((item) => item.incident_id === incident.id)
  const pending = usePendingVehicles()
  const error = useVehiclesError()
  const [chosen, setChosen] = useState('')

  const free = vehicles.filter(isFree)
  const canSend = !incident.closed_at && incident.verification_status !== 'dismissed'
  // A vehicle that stopped being free since it was chosen is no longer chosen
  const vehicleId = free.find((vehicle) => String(vehicle.id) === chosen)?.id

  return (
    <div className="incident-vehicles">
      <h4>Medios asignados</h4>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      {assignments.length === 0 ? (
        <p className="incidents-empty">Ninguno.</p>
      ) : (
        <ul>
          {assignments.map((assignment) => {
            const vehicle = vehicles.find((item) => item.id === assignment.vehicle_id)
            return (
              <li key={assignment.id}>
                <span>
                  <strong>{vehicle?.call_sign}</strong> · {vehicle && STATUS_LABELS[vehicle.status]}
                </span>
                <button
                  type="button"
                  disabled={pending.has(assignment.vehicle_id)}
                  onClick={() => releaseAssignment(assignment)}
                >
                  Liberar
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {canSend &&
        (free.length === 0 ? (
          <p className="incidents-empty">No quedan vehículos libres.</p>
        ) : (
          // Two steps on purpose: choosing the vehicle, then sending it
          <form
            onSubmit={async (event) => {
              event.preventDefault()
              if (vehicleId && (await assignVehicle(incident.id, vehicleId))) setChosen('')
            }}
          >
            <select
              required
              aria-label={`Vehículo para ${incident.code}`}
              value={chosen}
              onChange={(event) => setChosen(event.target.value)}
            >
              <option value="">Elige vehículo</option>
              {free.map((vehicle) => (
                <option key={vehicle.id} value={vehicle.id}>
                  {vehicle.call_sign} · {vehicle.type}
                </option>
              ))}
            </select>
            <button type="submit" className="primary" disabled={vehicleId !== undefined && pending.has(vehicleId)}>
              Enviar medio
            </button>
          </form>
        ))}
    </div>
  )
}
