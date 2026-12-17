// Road closures from GET /api/road-closures
import { useSyncExternalStore } from 'react'
import type { RoadClosure } from '../types/closures'
import { apiFetch, errorMessage, OFFLINE } from './api'

type State = { closures: RoadClosure[]; error: string | null }

const EMPTY: State = { closures: [], error: null }
let state = EMPTY

const listeners = new Set<() => void>()

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function set(changes: Partial<State>) {
  state = { ...state, ...changes }
  listeners.forEach((listener) => listener())
}

// Called by session.ts when the session ends, so the next person starts clean
export function resetClosures() {
  set(EMPTY)
}

export async function loadClosures() {
  try {
    const response = await apiFetch('/api/road-closures')
    if (response.ok) set({ closures: await response.json(), error: null })
    else set({ error: await errorMessage(response) })
  } catch {
    set({ error: OFFLINE })
  }
}

type NewClosure = { description: string; segment: RoadClosure['segment']; source: string; confirmed: boolean }

// Returns an error message, or null when saved. Confirming is a second request: the API keeps who did it and the source
export async function createClosure({ description, segment, source, confirmed }: NewClosure) {
  const post = (path: string, body: object) =>
    apiFetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  try {
    const response = await post('/api/road-closures', { description, segment })
    if (!response.ok) return await errorMessage(response)
    if (confirmed) {
      const { id } = (await response.json()) as RoadClosure
      const verification = await post(`/api/road-closures/${id}/verification`, { status: 'confirmed', source })
      if (!verification.ok) {
        await loadClosures()
        set({ error: `El corte se ha guardado sin confirmar: ${await errorMessage(verification)}` })
        return null
      }
    }
    await loadClosures()
    return null
  } catch {
    return OFFLINE
  }
}

export function useClosures() {
  return useSyncExternalStore(subscribe, () => state)
}
