// Calls from /api/calls: the last 24 hours, or the whole history
import { useSyncExternalStore } from 'react'
import type { Call } from '../types/calls'
import { apiFetch, errorMessage, OFFLINE } from './api'

let calls: Call[] = []
let error: string | null = null
let showHistory = false
// Only the answer to the latest request is kept, so toggling "Ver historial" fast cannot show stale data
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
export function resetCalls() {
  calls = []
  error = null
  showHistory = false
  latest++
  emit()
}

// Called after login, when the map page opens and after a test load
export async function loadCalls(includeHistory = showHistory) {
  showHistory = includeHistory
  const request = ++latest
  emit()
  try {
    const response = await apiFetch(`/api/calls${includeHistory ? '?include_history=true' : ''}`)
    if (request !== latest) return
    if (response.ok) {
      calls = await response.json()
      error = null
    } else error = await errorMessage(response)
  } catch {
    if (request !== latest) return
    error = OFFLINE
  }
  emit()
}

export function useCalls() {
  return useSyncExternalStore(subscribe, () => calls)
}

export function useCallsError() {
  return useSyncExternalStore(subscribe, () => error)
}

export function useShowHistory() {
  return useSyncExternalStore(subscribe, () => showHistory)
}

async function write(url: string, method: string, body?: unknown): Promise<string | null> {
  try {
    const response = await apiFetch(url, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    return response.ok ? null : await errorMessage(response)
  } catch {
    return OFFLINE
  }
}

// The AI reads one call and puts it in an incident. Returns the error to show, or null
export const groupCall = (id: number) => write(`/api/calls/${id}/group`, 'POST')

// A person moves a call to another incident, or out of any (incidentId null). Returns the error, or null
export const moveCall = (id: number, incidentId: number | null, reason: string) =>
  write(`/api/calls/${id}/incident`, 'PUT', { incident_id: incidentId, reason: reason.trim() || null })
