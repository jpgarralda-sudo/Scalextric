// Bases and municipalities from GET /api/bases and /api/municipalities, loaded after login
import { useSyncExternalStore } from 'react'
import type { Base, Municipality } from '../types/inventory'
import { apiFetch, errorMessage, OFFLINE } from './api'

type Reference = { bases: Base[]; municipalities: Municipality[]; error: string | null }

let state: Reference = { bases: [], municipalities: [], error: null }
const listeners = new Set<() => void>()

async function getJson<T>(url: string): Promise<T> {
  const response = await apiFetch(url)
  if (!response.ok) throw new Error(await errorMessage(response))
  return response.json()
}

// Called by session.ts once someone is logged in
export async function loadReference() {
  try {
    const [bases, municipalities] = await Promise.all([
      getJson<Base[]>('/api/bases'),
      getJson<Municipality[]>('/api/municipalities'),
    ])
    municipalities.sort((a, b) => a.name.localeCompare(b.name, 'es'))
    state = { bases, municipalities, error: null }
  } catch (cause) {
    state = { ...state, error: cause instanceof TypeError ? OFFLINE : (cause as Error).message }
  }
  listeners.forEach((listener) => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function useReference() {
  return useSyncExternalStore(subscribe, () => state)
}
