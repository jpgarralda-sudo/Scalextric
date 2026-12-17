// Traces the stretch of one road between two clicked points. Every position returned is on the road's own
// geometry (data/roads.geojson): nothing is routed through other roads or drawn freehand.
export type Point = [number, number] // [lon, lat], as in GeoJSON
export type Road = { ref: string; lines: Point[][] }

// How far from a road a click may be and still count as on it
export const MAX_DISTANCE_M = 400

type Snap = { a: Point; b: Point; point: Point; distance: number }

// Flat metres around the comarca's latitude: good enough to compare distances at this scale
const metres = (a: Point, b: Point) => Math.hypot((a[0] - b[0]) * 84_000, (a[1] - b[1]) * 111_000)
const key = (p: Point) => `${p[0]},${p[1]}`

// Closest position to the click on any piece of the road
function snap(road: Road, click: Point): Snap {
  let best: Snap | null = null
  for (const line of road.lines) {
    for (let i = 1; i < line.length; i++) {
      const a = line[i - 1]
      const b = line[i]
      const dx = (b[0] - a[0]) * 84_000
      const dy = (b[1] - a[1]) * 111_000
      const along = ((click[0] - a[0]) * 84_000 * dx + (click[1] - a[1]) * 111_000 * dy) / (dx * dx + dy * dy || 1)
      const t = Math.max(0, Math.min(1, along))
      const point: Point = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
      const distance = metres(click, point)
      if (!best || distance < best.distance) best = { a, b, point, distance }
    }
  }
  return best!
}

export function nearRoads(roads: Road[], click: Point): Road[] {
  return roads.filter((road) => snap(road, click).distance <= MAX_DISTANCE_M)
}

// Shortest way between two snapped positions without leaving the road (Dijkstra over its vertices)
function path(road: Road, start: Snap, end: Snap): { points: Point[]; length: number } | null {
  const graph = new Map<string, { point: Point; next: Map<string, number> }>()
  const node = (p: Point) => {
    let found = graph.get(key(p))
    if (!found) graph.set(key(p), (found = { point: p, next: new Map() }))
    return found
  }
  const link = (a: Point, b: Point) => {
    if (key(a) === key(b)) return
    node(a).next.set(key(b), metres(a, b))
    node(b).next.set(key(a), metres(a, b))
  }
  for (const line of road.lines) for (let i = 1; i < line.length; i++) link(line[i - 1], line[i])
  for (const s of [start, end]) {
    node(s.point)
    link(s.point, s.a)
    link(s.point, s.b)
  }
  // Both ends on the same piece: go straight along it
  if (key(start.a) === key(end.a) && key(start.b) === key(end.b)) link(start.point, end.point)

  const from = key(start.point)
  const to = key(end.point)
  const distance = new Map([[from, 0]])
  const previous = new Map<string, string>()
  const pending = new Set([from])
  while (pending.size > 0) {
    let current = ''
    for (const id of pending) if (!current || distance.get(id)! < distance.get(current)!) current = id
    pending.delete(current)
    if (current === to) break
    for (const [id, step] of graph.get(current)!.next) {
      const total = distance.get(current)! + step
      if (total < (distance.get(id) ?? Infinity)) {
        distance.set(id, total)
        previous.set(id, current)
        pending.add(id)
      }
    }
  }
  if (from === to || !previous.has(to)) return null
  const points: Point[] = [graph.get(to)!.point]
  for (let id = to; id !== from; ) {
    id = previous.get(id)!
    points.unshift(graph.get(id)!.point)
  }
  return { points, length: distance.get(to)! }
}

export type Trace = { road: string; points: Point[]; length: number }

// The road is the one that passes closest to both clicks, so a crossing does not pick the wrong one
export function trace(roads: Road[], first: Point, second: Point): Trace | string {
  const candidates = roads
    .map((road) => ({ road, start: snap(road, first), end: snap(road, second) }))
    .filter(({ start, end }) => start.distance <= MAX_DISTANCE_M && end.distance <= MAX_DISTANCE_M)
    .sort((x, y) => x.start.distance + x.end.distance - (y.start.distance + y.end.distance))
  if (candidates.length === 0) return 'Los dos puntos tienen que estar sobre la misma carretera.'
  for (const { road, start, end } of candidates) {
    const found = path(road, start, end)
    if (found) return { road: road.ref, ...found }
  }
  return 'No se puede unir esos dos puntos siguiendo la carretera. Prueba con puntos más cercanos.'
}
