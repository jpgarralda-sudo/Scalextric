// Incidents from /api/incidents, loaded after login
import { useSyncExternalStore } from 'react'
import type { Incident, NewIncident, Verification } from '../types/incidents'
import { apiFetch, errorMessage, OFFLINE } from './api'
import { loadVehicles } from './vehicles'

let incidents: Incident[] = []
let error: string | null = null
let showClosed = false
// Only the answer to the latest request is kept, so toggling "Ver cerrados" fast cannot show stale data
let latest = 0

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
export function resetIncidents() {
  incidents = []
  error = null
  showClosed = false
  latest++
  emit()
}

// Called by session.ts once someone is logged in, and after every change
export async function loadIncidents(includeClosed = showClosed) {
  showClosed = includeClosed
  const request = ++latest
  emit()
  try {
    const response = await apiFetch(`/api/incidents${includeClosed ? '?include_closed=true' : ''}`)
    if (request !== latest) return
    if (response.ok) {
      incidents = await response.json()
      error = null
    } else error = await errorMessage(response)
  } catch {
    if (request !== latest) return
    error = OFFLINE
  }
  emit()
}

// POST and reload; returns the error to show, or the saved incident
async function send(url: string, body: object): Promise<Incident | string> {
  try {
    const response = await apiFetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!response.ok) {
      const message = await errorMessage(response)
      // 409/404: someone else changed it meanwhile, so show what the server has now
      if (response.status === 409 || response.status === 404) await loadIncidents()
      return message
    }
    const saved: Incident = await response.json()
    await loadIncidents()
    return saved
  } catch {
    return OFFLINE
  }
}

export const createIncident = (input: NewIncident) => send('/api/incidents', input)

// text is the source when confirming and the reason otherwise. Returns the error to show, or null
export async function verifyIncident(id: number, status: Verification, text: string) {
  const body = status === 'confirmed' ? { status, source: text } : { status, reason: text }
  const result = await send(`/api/incidents/${id}/verification`, body)
  return typeof result === 'string' ? result : null
}

export async function closeIncident(id: number, reason: string) {
  const result = await send(`/api/incidents/${id}/close`, { reason })
  if (typeof result !== 'string') await loadVehicles() // closing releases its vehicles
  return typeof result === 'string' ? result : null
}

export async function reopenIncident(id: number, reason: string) {
  const result = await send(`/api/incidents/${id}/reopen`, { reason })
  return typeof result === 'string' ? result : null
}

export function useIncidents() {
  return useSyncExternalStore(subscribe, () => incidents)
}

export function useIncidentsError() {
  return useSyncExternalStore(subscribe, () => error)
}

export function useShowClosed() {
  return useSyncExternalStore(subscribe, () => showClosed)
}
