// Who is logged in. The session itself is an HttpOnly cookie the page cannot read
import { useSyncExternalStore } from 'react'
import type { User } from '../types/inventory'
import { errorMessage, OFFLINE, setUnauthorizedHandler } from './api'
import { loadCalls, resetCalls } from './calls'
import { resetClosures } from './closures'
import { resetEquipment } from './equipment'
import { loadIncidents, resetIncidents } from './incidents'
import { loadReference } from './reference'
import { loadVehicles, resetVehicles } from './vehicles'

type Session = { user: User | null; checked: boolean }

let state: Session = { user: null, checked: false }
const listeners = new Set<() => void>()

function set(next: Session) {
  state = next
  listeners.forEach((listener) => listener())
}

function end() {
  resetVehicles()
  resetIncidents()
  resetCalls()
  resetClosures()
  resetEquipment()
  set({ user: null, checked: true })
}

function start(user: User) {
  set({ user, checked: true })
  loadVehicles()
  loadReference()
  loadIncidents()
  loadCalls()
}

async function checkSession() {
  try {
    const response = await fetch('/api/auth/me')
    if (response.ok) return start(await response.json())
  } catch {
    // Offline: the login screen shows the error when the person tries to sign in
  }
  // A login that finished meanwhile wins over this older answer
  if (!state.user) set({ user: null, checked: true })
}

checkSession()
setUnauthorizedHandler(() => {
  if (state.user) end()
})

// Returns the error to show, or null when the person is in
export async function login(username: string, password: string): Promise<string | null> {
  try {
    const response = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
    if (!response.ok) return await errorMessage(response)
    start(await response.json())
    return null
  } catch {
    return OFFLINE
  }
}

// Returns the error to show; on failure the person stays in, so they know the session is still open
export async function logout(): Promise<string | null> {
  try {
    const response = await fetch('/api/auth/logout', { method: 'POST' })
    if (!response.ok) return `No se ha podido cerrar la sesión. ${await errorMessage(response)}`
  } catch {
    return `No se ha podido cerrar la sesión. ${OFFLINE}`
  }
  end()
  return null
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function useSession() {
  return useSyncExternalStore(subscribe, () => state)
}
