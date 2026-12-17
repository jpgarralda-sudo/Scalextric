import { useState } from 'react'
import { useIncidents } from '../data/incidents'
import { useReference } from '../data/reference'
import {
  assignVehicle,
  isFree,
  setVehicleStatus,
  useAssignments,
  usePendingVehicles,
  useVehicles,
  useVehiclesError,
} from '../data/vehicles'
import { incidentTitle } from '../types/incidents'
import { STATUS_LABELS, type ResourceStatus, type Vehicle } from '../types/inventory'

const BLOCKS = { breakdown: 'avería abierta', itv_expired: 'ITV caducada' }

function crewState(vehicle: Vehicle) {
  if (vehicle.crew_count >= vehicle.min_crew) return { key: 'full', label: 'Completa' }
  if (vehicle.crew_count > 0) return { key: 'partial', label: 'Incompleta' }
  return { key: 'empty', label: 'Sin dotación' }
}

// Two steps on purpose: choosing the incident, then confirming
function Dispatch({ vehicle }: { vehicle: Vehicle }) {
  const [open, setOpen] = useState(false)
  const [destination, setDestination] = useState('')
  const incidents = useIncidents().filter((item) => !item.closed_at && item.verification_status !== 'dismissed')

  if (!open) {
    return (
      <button type="button" className="send" onClick={() => setOpen(true)}>
        Enviar a emergencia
      </button>
    )
  }

  return (
    <form
      className="dispatch"
      onSubmit={(event) => {
        event.preventDefault()
        assignVehicle(Number(destination), vehicle.id)
        setOpen(false)
        setDestination('')
      }}
    >
      {incidents.length === 0 ? (
        <span>No hay incidentes abiertos: créalo primero en el Mapa.</span>
      ) : (
        <>
          <select
            required
            autoFocus
            aria-label={`Destino de ${vehicle.call_sign}`}
            value={destination}
            onChange={(event) => setDestination(event.target.value)}
          >
            <option value="">Elige incidente</option>
            {incidents.map((incident) => (
              <option key={incident.id} value={incident.id}>
                {incident.code} · {incidentTitle(incident)} · {incident.municipality ?? 'Sin municipio'}
              </option>
            ))}
          </select>
          <button type="submit" className="send">
            Confirmar envío
          </button>
        </>
      )}
      <button type="button" onClick={() => setOpen(false)}>
        Cancelar
      </button>
    </form>
  )
}

export function VehicleList() {
  const vehicles = useVehicles()
  const assignments = useAssignments()
  const error = useVehiclesError()
  const pending = usePendingVehicles()
  const { bases } = useReference()
  const incidents = useIncidents()
  const [onlyFree, setOnlyFree] = useState(false)

  const freeCount = vehicles.filter(isFree).length
  const shown = onlyFree ? vehicles.filter(isFree) : vehicles

  return (
    <section className="fleet" aria-labelledby="fleet-title">
      <h2 id="fleet-title">Vehículos</h2>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      <div className="fleet-bar">
        <p aria-live="polite">
          <strong>{freeCount}</strong> de {vehicles.length} libres con dotación completa
        </p>
        <label>
          <input
            type="checkbox"
            checked={onlyFree}
            onChange={(event) => setOnlyFree(event.target.checked)}
          />
          Ver solo los libres
        </label>
      </div>

      {shown.length === 0 && <p className="fleet-note">Ahora mismo no hay ningún vehículo libre.</p>}

      {bases.map((base) => {
        const parked = shown.filter((vehicle) => vehicle.base_id === base.id)
        if (parked.length === 0) return null

        return (
          <div key={base.id}>
            <h3>{base.name}</h3>
            <ul>
              {parked.map((vehicle) => {
                const crew = crewState(vehicle)
                const active = assignments.find((item) => item.vehicle_id === vehicle.id)
                const target = incidents.find((item) => item.id === active?.incident_id)
                return (
                  <li key={vehicle.id} data-status={vehicle.status}>
                    <div className="fleet-name">
                      <strong>{vehicle.call_sign}</strong>
                      <span>{vehicle.type}</span>
                    </div>
                    <span className="crew" data-crew={crew.key}>
                      {crew.label} ({vehicle.crew_count} de {vehicle.min_crew})
                    </span>
                    {vehicle.blocked_by.length > 0 && (
                      <span className="blocked">
                        No se puede enviar: {vehicle.blocked_by.map((block) => BLOCKS[block]).join(' y ')}
                      </span>
                    )}
                    <span className="fleet-data">
                      {vehicle.water_capacity_l > 0 &&
                        `${vehicle.water_capacity_l.toLocaleString('es-ES', { useGrouping: 'always' })} L de agua · `}
                      {vehicle.fuel_percent} % combustible
                    </span>
                    <select
                      aria-label={`Estado de ${vehicle.call_sign}`}
                      value={vehicle.status}
                      disabled={pending.has(vehicle.id)}
                      aria-busy={pending.has(vehicle.id)}
                      onChange={(event) =>
                        setVehicleStatus(vehicle.id, event.target.value as ResourceStatus)
                      }
                    >
                      {Object.entries(STATUS_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                    {active && (
                      <p className="assignment">
                        Enviado a <strong>{target ? `${target.code} · ${incidentTitle(target)}` : 'un incidente'}</strong> a las{' '}
                        {new Date(active.assigned_at).toLocaleTimeString('es-ES', {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </p>
                    )}
                    {isFree(vehicle) && !pending.has(vehicle.id) && <Dispatch vehicle={vehicle} />}
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })}

      <p className="fleet-note">
        Datos simulados. Un vehículo se envía a un incidente abierto y queda libre al volver a «Disponible».
      </p>
    </section>
  )
}
