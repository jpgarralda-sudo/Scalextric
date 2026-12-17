// Admin area calls (/api/admin). They throw an Error whose message is ready to show
import type { AdminBase, AdminEquipment, AdminPerson, AdminUser, AdminVehicle, AuditEntry, MaintenanceRecord } from '../types/inventory'
import { apiFetch, errorMessage, OFFLINE } from './api'

export type UserFields = Omit<AdminUser, 'id' | 'username'>

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await apiFetch(url, init)
  } catch {
    throw new Error(OFFLINE)
  }
  if (!response.ok) throw new Error(await errorMessage(response))
  return response.status === 204 ? (undefined as T) : response.json()
}

const send = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const listUsers = () => call<AdminUser[]>('/api/admin/users')

// reason: optional, kept in the audit log
export const createUser = (user: UserFields & { username: string; password: string; reason?: string }) =>
  call<AdminUser>('/api/admin/users', send('POST', user))

export const updateUser = (id: number, changes: Partial<UserFields> & { reason?: string }) =>
  call<AdminUser>(`/api/admin/users/${id}`, send('PATCH', changes))

export const setPassword = (id: number, password: string, reason?: string) =>
  call<void>(`/api/admin/users/${id}/password`, send('PUT', { password, reason }))

// Loads the 20 scripted test calls; reason: optional, kept in the audit log
export const seedCalls = (reason?: string) => call<{ count: number }>('/api/admin/calls/seed', send('POST', { reason }))

export const listAudit = (actor: string) =>
  call<AuditEntry[]>('/api/admin/audit' + (actor ? `?actor=${encodeURIComponent(actor)}` : ''))

type Values = Record<string, unknown>

export const listAdminBases = () => call<AdminBase[]>('/api/admin/bases')
export const createBase = (values: Values) => call<AdminBase>('/api/admin/bases', send('POST', values))
export const updateBase = (id: number, values: Values) =>
  call<AdminBase>(`/api/admin/bases/${id}`, send('PATCH', values))

export const listAdminVehicles = () => call<AdminVehicle[]>('/api/admin/vehicles')
export const createVehicle = (values: Values) => call<AdminVehicle>('/api/admin/vehicles', send('POST', values))
export const updateVehicle = (id: number, values: Values) =>
  call<AdminVehicle>(`/api/admin/vehicles/${id}`, send('PATCH', values))

export const listAdminPersonnel = () => call<AdminPerson[]>('/api/admin/personnel')
export const createPersonnel = (values: Values) => call<AdminPerson>('/api/admin/personnel', send('POST', values))
export const updatePersonnel = (id: number, values: Values) =>
  call<AdminPerson>(`/api/admin/personnel/${id}`, send('PATCH', values))

export const listAdminEquipment = () => call<AdminEquipment[]>('/api/admin/equipment')
export const createEquipment = (values: Values) => call<AdminEquipment>('/api/admin/equipment', send('POST', values))
export const updateEquipment = (id: number, values: Values) =>
  call<AdminEquipment>(`/api/admin/equipment/${id}`, send('PATCH', values))

export const listMaintenance = () => call<MaintenanceRecord[]>('/api/admin/maintenance')
export const createMaintenance = (values: Values) =>
  call<MaintenanceRecord>('/api/admin/maintenance', send('POST', values))
export const updateMaintenance = (id: number, values: Values) =>
  call<MaintenanceRecord>(`/api/admin/maintenance/${id}`, send('PATCH', values))
