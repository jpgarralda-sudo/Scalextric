// Shapes follow backend/migrations/001_initial_schema.sql and docs/api-contract.md

export type ResourceStatus =
  | 'available'
  | 'en_route'
  | 'on_scene'
  | 'returning'
  | 'out_of_service'

export type Base = {
  id: number
  name: string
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

export type Municipality = {
  ine_code: string
  name: string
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
