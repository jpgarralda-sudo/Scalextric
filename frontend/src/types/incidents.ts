// Shapes follow backend/app/incidents.py (GET /api/incidents)

export type EventType =
  | 'generic'
  | 'fire'
  | 'collapse'
  | 'traffic_accident'
  | 'flood'
  | 'rescue'
  | 'road_closure'
  | 'other'

export type Verification = 'unverified' | 'confirmed' | 'dismissed'

export const EVENT_TYPE_LABELS: Record<EventType, string> = {
  generic: 'Genérico',
  fire: 'Incendio',
  collapse: 'Derrumbe',
  traffic_accident: 'Accidente de tráfico',
  flood: 'Inundación',
  rescue: 'Rescate',
  road_closure: 'Corte de carretera',
  other: 'Otro',
}

export const VERIFICATION_LABELS: Record<Verification, string> = {
  unverified: 'Sin comprobar',
  confirmed: 'Confirmado',
  dismissed: 'Descartado',
}

export type Incident = {
  id: number
  code: string // INC-0007: the id people see and say
  event_type: EventType
  custom_type: string | null
  municipality: string | null
  description: string | null
  lat: number | null // null: not located yet
  lon: number | null
  radius_m: number | null // 0: exact point; above 0: zone estimated from calls (AI); null: not located
  origin: 'manual' | 'ai'
  created_by: string | null
  created_at: string
  verification_status: Verification
  verification_source: string | null
  verified_by: string | null
  verified_at: string | null
  closed_at: string | null
  closed_by: string | null
  closure_reason: string | null
}

export type NewIncident = {
  event_type: EventType
  custom_type?: string
  municipality: string
  description?: string
  lat: number
  lon: number
}

// "Fuga de gas" for an 'other' incident, the type's label otherwise
export const incidentTitle = (incident: Incident) =>
  incident.event_type === 'other' && incident.custom_type
    ? incident.custom_type
    : EVENT_TYPE_LABELS[incident.event_type]
