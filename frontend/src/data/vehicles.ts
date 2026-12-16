// Temporary source for the vehicle screen: the CSV files in data/.
// Replace with GET and PATCH /api/vehicles once T14 is done
import { useSyncExternalStore } from 'react'
import basesCsv from '../../../data/bases.csv?raw'
import municipalitiesCsv from '../../../data/municipalities.csv?raw'
import personnelCsv from '../../../data/personnel.csv?raw'
import vehiclesCsv from '../../../data/vehicles.csv?raw'
import type { Assignment, Base, Municipality, ResourceStatus, Vehicle } from '../types/inventory'
import { parseCsv } from './csv'

// Ids are local to the screen; the database assigns its own
export const bases: Base[] = parseCsv(basesCsv).map((row, i) => ({ id: i + 1, name: row.name }))

export const municipalities: Municipality[] = parseCsv(municipalitiesCsv)
  .map((row) => ({ ine_code: row.ine_code, name: row.name }))
  .sort((a, b) => a.name.localeCompare(b.name, 'es'))

const personnel = parseCsv(personnelCsv)

// Fictitious operator, until there is a login
const ACTOR = 'OP-01'

let assignments: Assignment[] = []

let vehicles: Vehicle[] = parseCsv(vehiclesCsv).map((row, i) => ({
  id: i + 1,
  call_sign: row.call_sign,
  type: row.type,
  status: row.status as ResourceStatus,
  base_id: bases.find((base) => base.name === row.base)!.id,
  min_crew: Number(row.min_crew),
  crew_count: personnel.filter(
    (person) => person.vehicle === row.call_sign && person.status !== 'out_of_service',
  ).length,
  water_capacity_l: Number(row.water_capacity_l),
  fuel_percent: Number(row.fuel_percent),
}))

const listeners = new Set<() => void>()

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function emit() {
  listeners.forEach((listener) => listener())
}

function updateStatus(id: number, status: ResourceStatus) {
  vehicles = vehicles.map((vehicle) => (vehicle.id === id ? { ...vehicle, status } : vehicle))
}

// State is kept outside the page so changes survive switching tabs (not a reload)
export function setVehicleStatus(id: number, status: ResourceStatus) {
  updateStatus(id, status)
  // Back at base or out of service: the vehicle no longer works on an emergency
  if (status === 'available' || status === 'out_of_service') {
    const now = new Date().toISOString()
    assignments = assignments.map((item) =>
      item.vehicle_id === id && !item.released_at ? { ...item, released_at: now } : item,
    )
  }
  emit()
}

export const isFree = (vehicle: Vehicle) =>
  vehicle.status === 'available' && vehicle.crew_count >= vehicle.min_crew

// Only a person triggers this. The API must enforce the same rule (T20)
export function sendVehicle(id: number, municipalityCode: string) {
  const vehicle = vehicles.find((item) => item.id === id)
  if (!vehicle || !isFree(vehicle)) return

  assignments = [
    ...assignments,
    {
      id: assignments.length + 1,
      vehicle_id: id,
      municipality_code: municipalityCode,
      assigned_by: ACTOR,
      assigned_at: new Date().toISOString(),
      released_at: null,
    },
  ]
  updateStatus(id, 'en_route')
  emit()
}

export function useVehicles() {
  return useSyncExternalStore(subscribe, () => vehicles)
}

export function useAssignments() {
  return useSyncExternalStore(subscribe, () => assignments)
}
