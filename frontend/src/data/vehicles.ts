// Vehicles come from GET and PATCH /api/vehicles; bases and municipalities are fixed data in data/.
// Assignments (the destination) stay in memory until incidents exist (T30)
import { useSyncExternalStore } from 'react'
import basesCsv from '../../../data/bases.csv?raw'
import municipalitiesCsv from '../../../data/municipalities.csv?raw'
import type { Assignment, Base, Municipality, ResourceStatus, Vehicle } from '../types/inventory'
import { parseCsv } from './csv'

// Ids follow the row order of bases.csv, the order load_db.py inserts them in
export const bases: Base[] = parseCsv(basesCsv).map((row, i) => ({ id: i + 1, name: row.name }))

export const municipalities: Municipality[] = parseCsv(municipalitiesCsv)
  .map((row) => ({ ine_code: row.ine_code, name: row.name }))
  .sort((a, b) => a.name.localeCompare(b.name, 'es'))

// Fictitious operator, until there is a login
const ACTOR = 'OP-01'

let assignments: Assignment[] = []

let vehicles: Vehicle[] = []
let error: string | null = null
// Vehicles waiting for the server; their controls are locked so answers cannot cross
let pending: ReadonlySet<number> = new Set()

const OFFLINE = 'No se puede conectar con el servidor.'

// Error shape of the API: { detail: { code, message } } (docs/api-contract.md)
async function errorMessage(response: Response) {
  const body = await response.json().catch(() => null)
  if (body?.detail?.message) return body.detail.message
  // 502-504: the Vite proxy is up but the backend is not
  return response.status >= 502 ? OFFLINE : `Error del servidor (${response.status}).`
}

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

async function loadVehicles() {
  try {
    const response = await fetch('/api/vehicles')
    if (response.ok) vehicles = await response.json()
    else error = await errorMessage(response)
  } catch {
    error = OFFLINE
  }
  emit()
}

loadVehicles()

// The screen changes only after the server has saved the new status
export async function setVehicleStatus(id: number, status: ResourceStatus): Promise<boolean> {
  if (pending.has(id)) return false
  pending = new Set(pending).add(id)
  emit()
  try {
    const response = await fetch(`/api/vehicles/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status, actor: ACTOR }),
    })
    if (!response.ok) {
      error = await errorMessage(response)
      return false
    }
    const saved: Vehicle = await response.json()
    vehicles = vehicles.map((vehicle) => (vehicle.id === id ? saved : vehicle))
    error = null
  } catch {
    error = OFFLINE
    return false
  } finally {
    pending = new Set([...pending].filter((item) => item !== id))
    emit()
  }
  // Back at base or out of service: the vehicle no longer works on an emergency
  if (status === 'available' || status === 'out_of_service') {
    const now = new Date().toISOString()
    assignments = assignments.map((item) =>
      item.vehicle_id === id && !item.released_at ? { ...item, released_at: now } : item,
    )
  }
  emit()
  return true
}

export const isFree = (vehicle: Vehicle) =>
  vehicle.status === 'available' && vehicle.crew_count >= vehicle.min_crew

// Only a person triggers this. The API must enforce the same rule (T20)
export async function sendVehicle(id: number, municipalityCode: string) {
  const vehicle = vehicles.find((item) => item.id === id)
  if (!vehicle || !isFree(vehicle)) return
  if (!(await setVehicleStatus(id, 'en_route'))) return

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
  emit()
}

export function useVehicles() {
  return useSyncExternalStore(subscribe, () => vehicles)
}

export function usePendingVehicles() {
  return useSyncExternalStore(subscribe, () => pending)
}

export function useVehiclesError() {
  return useSyncExternalStore(subscribe, () => error)
}

export function useAssignments() {
  return useSyncExternalStore(subscribe, () => assignments)
}
