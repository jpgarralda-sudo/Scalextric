// Equipment comes from GET /api/equipment; stock in and out goes through POST .../movements
import { useSyncExternalStore } from 'react'
import type { Equipment } from '../types/inventory'
import { apiFetch, errorMessage, OFFLINE } from './api'

type State = {
  items: Equipment[]
  loaded: boolean
  error: string | null
  // The item whose movement failed, so the message shows next to it; null: the list did not load
  errorId: number | null
  // Items waiting for the server; their controls are locked so a movement is not sent twice
  pending: ReadonlySet<number>
}

const EMPTY: State = { items: [], loaded: false, error: null, errorId: null, pending: new Set() }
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
export function resetEquipment() {
  set(EMPTY)
}

export async function loadEquipment() {
  try {
    const response = await apiFetch('/api/equipment')
    if (response.ok) set({ items: await response.json(), loaded: true, error: null, errorId: null })
    else set({ error: await errorMessage(response), errorId: null })
  } catch {
    set({ error: OFFLINE, errorId: null })
  }
}

// Negative takes units out, positive brings them back. True once the server has saved it
export async function moveEquipment(id: number, quantity: number, reason: string): Promise<boolean> {
  if (state.pending.has(id)) return false
  set({ pending: new Set(state.pending).add(id) })
  try {
    const response = await apiFetch(`/api/equipment/${id}/movements`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ quantity, reason: reason.trim() || null }),
    })
    if (!response.ok) {
      const message = await errorMessage(response)
      await loadEquipment() // someone else may have moved units: show the real stock
      set({ error: message, errorId: id })
      return false
    }
    const saved: Equipment = await response.json()
    set({ items: state.items.map((item) => (item.id === id ? saved : item)), error: null, errorId: null })
    return true
  } catch {
    set({ error: OFFLINE, errorId: id })
    return false
  } finally {
    set({ pending: new Set([...state.pending].filter((item) => item !== id)) })
  }
}

export function useEquipment() {
  return useSyncExternalStore(subscribe, () => state)
}
