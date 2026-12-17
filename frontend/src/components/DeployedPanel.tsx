import { useIncidents } from '../data/incidents'
import {
  releaseAssignment,
  setVehicleStatus,
  useAssignments,
  usePendingVehicles,
  useVehicles,
  useVehiclesError,
} from '../data/vehicles'
import { incidentTitle } from '../types/incidents'
import { DEPLOYED_STATUSES, STATUS_LABELS, type ResourceStatus } from '../types/inventory'

const time = (iso: string) => new Date(iso).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })

// Every vehicle that is out, or assigned to an incident: where it goes and in what state it is
export function DeployedPanel({ onSelect }: { onSelect: (incidentId: number) => void }) {
  const vehicles = useVehicles()
  const assignments = useAssignments()
  const incidents = useIncidents()
  const pending = usePendingVehicles()
  const error = useVehiclesError()

  const deployed = vehicles
    .map((vehicle) => ({ vehicle, assignment: assignments.find((item) => item.vehicle_id === vehicle.id) }))
    .filter(({ vehicle, assignment }) => assignment || DEPLOYED_STATUSES.includes(vehicle.status))

  return (
    <section className="deployed" aria-labelledby="deployed-title">
      <h2 id="deployed-title">Medios desplegados</h2>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      {deployed.length === 0 ? (
        <p className="incidents-empty">No hay medios desplegados.</p>
      ) : (
        <ul>
          {deployed.map(({ vehicle, assignment }) => {
            const incident = incidents.find((item) => item.id === assignment?.incident_id)
            return (
              <li key={vehicle.id}>
                <span>
                  <strong>{vehicle.call_sign}</strong> {vehicle.type}
                </span>
                {incident ? (
                  <button type="button" className="link" onClick={() => onSelect(incident.id)}>
                    {incident.code} · {incidentTitle(incident)}
                    {incident.municipality && ` · ${incident.municipality}`}
                  </button>
                ) : (
                  <span>Sin incidente asignado</span>
                )}
                <span>{assignment && `Enviado a las ${time(assignment.assigned_at)}`}</span>
                <select
                  aria-label={`Estado de ${vehicle.call_sign}`}
                  value={vehicle.status}
                  disabled={pending.has(vehicle.id)}
                  onChange={(event) => setVehicleStatus(vehicle.id, event.target.value as ResourceStatus)}
                >
                  {Object.entries(STATUS_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
                {assignment && (
                  <button type="button" disabled={pending.has(vehicle.id)} onClick={() => releaseAssignment(assignment)}>
                    Liberar
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
