// Vehicles come from GET and PATCH /api/vehicles; assignments (which incident each one is on)
// from /api/assignments. The server decides both: after every change they are read again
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

async function getList<T>(url: string): Promise<T[] | null> {
  const response = await apiFetch(url)
  if (response.ok) return response.json()
  error = await errorMessage(response)
  return null
}

// Vehicles and active assignments together, so the screen never mixes old and new
async function reload() {
  try {
    const [nextVehicles, nextAssignments] = await Promise.all([
      getList<Vehicle>('/api/vehicles'),
      getList<Assignment>('/api/assignments?active=true'),
    ])
    if (nextVehicles) vehicles = nextVehicles
    if (nextAssignments) assignments = nextAssignments
  } catch {
    error = OFFLINE
  }
  emit()
}

// Called by session.ts once someone is logged in, by the map while it is open and after closing an incident
export async function loadVehicles() {
  error = null
  await reload()
}

// One change at a time per vehicle. The screen changes only after the server has saved it
async function change(vehicleId: number, url: string, method: 'PATCH' | 'POST', body?: object): Promise<boolean> {
  if (pending.has(vehicleId)) return false
  pending = new Set(pending).add(vehicleId)
  error = null
  emit()
  let saved = false
  try {
    const response = await apiFetch(url, {
      method,
      headers: body && { 'Content-Type': 'application/json' },
      body: body && JSON.stringify(body),
    })
    saved = response.ok
    if (!saved) error = await errorMessage(response)
  } catch {
    error = OFFLINE
  }
  // Also after a refusal: someone else may have changed it meanwhile
  await reload()
  pending = new Set([...pending].filter((item) => item !== vehicleId))
  emit()
  return saved
}

export const setVehicleStatus = (id: number, status: ResourceStatus) =>
  change(id, `/api/vehicles/${id}`, 'PATCH', { status })

// Only a person triggers these two. The server checks breakdown, ITV, crew and availability
export const assignVehicle = (incidentId: number, vehicleId: number) =>
  change(vehicleId, `/api/incidents/${incidentId}/assignments`, 'POST', { vehicle_id: vehicleId })

export const releaseAssignment = (assignment: Assignment) =>
  change(assignment.vehicle_id, `/api/assignments/${assignment.id}/release`, 'POST')

export const isFree = (vehicle: Vehicle) =>
  vehicle.status === 'available' && vehicle.crew_count >= vehicle.min_crew && vehicle.blocked_by.length === 0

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
