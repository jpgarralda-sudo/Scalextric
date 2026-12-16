// Vehicles come from GET and PATCH /api/vehicles.
// Assignments (the destination) stay in memory until incidents exist (T30)
import { useSyncExternalStore } from 'react'
import type { Assignment, ResourceStatus, Vehicle } from '../types/inventory'
import { apiFetch, errorMessage, OFFLINE } from './api'

let assignments: Assignment[] = []

let vehicles: Vehicle[] = []
let error: string | null = null
// Vehicles waiting for the server; their controls are locked so answers cannot cross
let pending: ReadonlySet<number> = new Set()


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

// Called by session.ts when the session ends, so the next person starts clean
export function resetVehicles() {
  vehicles = []
  assignments = []
  pending = new Set()
  error = null
  emit()
}

// Called by session.ts once someone is logged in
export async function loadVehicles() {
  error = null
  try {
    const response = await apiFetch('/api/vehicles')
    if (response.ok) vehicles = await response.json()
    else error = await errorMessage(response)
  } catch {
    error = OFFLINE
  }
  emit()
}

// The screen changes only after the server has saved the new status
// municipalityCode only on a dispatch: the server keeps it in audit_log
export async function setVehicleStatus(
  id: number,
  status: ResourceStatus,
  municipalityCode?: string,
): Promise<boolean> {
  if (pending.has(id)) return false
  pending = new Set(pending).add(id)
  emit()
  try {
    const response = await apiFetch(`/api/vehicles/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status, municipality_code: municipalityCode }),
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
  vehicle.status === 'available' && vehicle.crew_count >= vehicle.min_crew && vehicle.blocked_by.length === 0

// Only a person triggers this. The API must enforce the same rule (T20)
export async function sendVehicle(id: number, municipalityCode: string, assignedBy: string) {
  const vehicle = vehicles.find((item) => item.id === id)
  if (!vehicle || !isFree(vehicle)) return
  if (!(await setVehicleStatus(id, 'en_route', municipalityCode))) return

  assignments = [
    ...assignments,
    {
      id: assignments.length + 1,
      vehicle_id: id,
      municipality_code: municipalityCode,
      assigned_by: assignedBy,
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
