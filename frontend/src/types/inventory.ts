// Shapes follow backend/migrations/001_initial_schema.sql and docs/api-contract.md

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

// GET /api/vehicles. `assignable` and `blocked_reason` are left out on purpose:
// the server computes them from maintenance records, which the screen lacks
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
}

// GET /api/municipalities
export type Municipality = {
  ine_code: string
  name: string
  lat: number
  lon: number
}

// Mirrors the `assignments` table. The table points to an incident; until
// incidents exist (T30) the destination is a municipality
export type Assignment = {
  id: number
  vehicle_id: number
  municipality_code: string
  assigned_by: string
  assigned_at: string
  released_at: string | null
}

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
