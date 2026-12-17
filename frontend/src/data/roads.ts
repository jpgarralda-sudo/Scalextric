// The comarca's roads (IGR-RT, CNIG). Loaded only when somebody starts a closure: it is not needed to see the map.
import type { Point, Road } from './trace'

type Geometry = { type: 'LineString'; coordinates: Point[] } | { type: 'MultiLineString'; coordinates: Point[][] }
type Collection = { features: { geometry: Geometry; properties: { ref: string } }[] }

export async function loadRoads(): Promise<Road[]> {
  const { default: raw } = await import('../../../data/roads.geojson?raw')
  return (JSON.parse(raw) as Collection).features.map(({ geometry, properties }) => ({
    ref: properties.ref,
    lines: geometry.type === 'LineString' ? [geometry.coordinates] : geometry.coordinates,
  }))
}
