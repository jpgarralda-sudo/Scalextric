// Who is logged in. The session itself is an HttpOnly cookie the page cannot read
import { useSyncExternalStore } from 'react'
import type { User } from '../types/inventory'
import { errorMessage, OFFLINE, setUnauthorizedHandler } from './api'
import { loadReference } from './reference'
import { loadVehicles } from './vehicles'

type Session = { user: User | null; checked: boolean }

let state: Session = { user: null, checked: false }
const listeners = new Set<() => void>()

function set(next: Session) {
  state = next
  listeners.forEach((listener) => listener())
}

function start(user: User) {
  set({ user, checked: true })
  loadVehicles()
  loadReference()
}

async function checkSession() {
  try {
    const response = await fetch('/api/auth/me')
    if (response.ok) return start(await response.json())
  } catch {
    // Offline: the login screen shows the error when the person tries to sign in
  }
  set({ user: null, checked: true })
}

checkSession()
setUnauthorizedHandler(() => {
  if (state.user) set({ user: null, checked: true })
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

export async function logout() {
  await fetch('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
  set({ user: null, checked: true })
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
