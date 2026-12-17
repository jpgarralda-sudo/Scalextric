// Shapes follow backend/migrations/001_initial_schema.sql and docs/api-contract.md

// Shown wherever a vehicle's or a person's status appears
export const STATUS_LABELS: Record<ResourceStatus, string> = {
  available: 'Disponible',
  en_route: 'En camino',
  on_scene: 'En intervención',
  returning: 'De regreso',
  out_of_service: 'Fuera de servicio',
}

export type ResourceStatus =
  | 'available'
  | 'en_route'
  | 'on_scene'
  | 'returning'
  | 'out_of_service'

// GET /api/bases. municipality_code is null for bases outside the Jiloca
export type Base = {
  id: number
  name: string
  municipality_code: string | null
  lat: number
  lon: number
}

// GET /api/vehicles
export type Vehicle = {
  id: number
  call_sign: string
  type: string
  status: ResourceStatus
  base_id: number
  min_crew: number
  crew_count: number
  water_capacity_l: number
  fuel_percent: number
  blocked_by: ('breakdown' | 'itv_expired')[] // open breakdown or expired ITV: cannot be dispatched
}

// GET /api/municipalities
export type Municipality = {
  ine_code: string
  name: string
  lat: number
  lon: number
}

// GET /api/localities: villages that belong to a municipality
export type Locality = {
  ine_code: string
  name: string
  municipality: string
  lat: number
  lon: number
}

// GET /api/assignments: a vehicle sent to an incident. People travel with their vehicle
export type Assignment = {
  id: number
  incident_id: number
  vehicle_id: number
  assigned_by: string
  assigned_at: string
  released_at: string | null
}

// Statuses of a vehicle that is out on an emergency
export const DEPLOYED_STATUSES: ResourceStatus[] = ['en_route', 'on_scene', 'returning']

// GET /api/auth/me
export type User = {
  id: number
  username: string
  first_name: string
  last_name: string
  is_admin: boolean
}

// GET /api/admin/users
export type AdminUser = {
  id: number
  username: string
  first_name: string
  last_name: string
  email: string
  is_admin: boolean
  active: boolean
}

// GET /api/admin/audit
export type AuditEntry = {
  id: number
  occurred_at: string
  actor: string
  action: string
  entity_type: string
  entity_id: number | null
  reason: string | null
  details: Record<string, unknown> | null
}

// GET /api/admin/bases (includes retired ones)
export type AdminBase = Base & { retired_at: string | null }

// GET /api/admin/vehicles (includes retired ones)
export type AdminVehicle = Vehicle & { retired_at: string | null }

// GET /api/admin/personnel (includes retired ones)
export type AdminPerson = {
  id: number
  call_sign: string
  role: string
  shift: string
  base_id: number | null
  vehicle_id: number | null
  status: ResourceStatus
  retired_at: string | null
}

// GET /api/admin/equipment (includes retired ones)
export type AdminEquipment = {
  id: number
  type: string
  total_quantity: number
  available_quantity: number
  min_recommended: number
  below_minimum: boolean
  location: string
  check_due_date: string | null // YYYY-MM-DD
  retired_at: string | null
}

// GET /api/admin/maintenance
export type MaintenanceRecord = {
  id: number
  vehicle_id: number
  kind: 'preventive' | 'breakdown'
  opened_at: string
  closed_at: string | null
  next_check_date: string | null
  itv_expiry_date: string | null
  notes: string | null
}

// GET /api/equipment (only items in use)
export type Equipment = Omit<AdminEquipment, 'retired_at'>
