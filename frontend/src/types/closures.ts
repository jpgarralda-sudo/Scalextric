import type { Verification } from './incidents'

// GET /api/road-closures. segment is GeoJSON: positions are [lon, lat]
export type RoadClosure = {
  id: number
  description: string
  segment: { type: 'LineString'; coordinates: [number, number][] } | null
  call_id: number | null
  verification_status: Verification
  verification_source: string | null
  verified_by: string | null
  verified_at: string | null
  created_at: string
}
