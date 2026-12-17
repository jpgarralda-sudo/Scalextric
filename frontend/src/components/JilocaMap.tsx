import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef } from 'react'
import { useReference } from '../data/reference'
import type { Point, Road } from '../data/trace'
import type { RoadClosure } from '../types/closures'
import { useAssignments } from '../data/vehicles'
import { callTime, isRecent, type Call } from '../types/calls'
import { incidentTitle, VERIFICATION_LABELS, type Incident } from '../types/incidents'
import { EVENT_ICON, SHAPES } from './iconShapes'

// IGN base map (WMTS service, no API key). The attribution is mandatory.
const TILE_URL =
  'https://www.ign.es/wmts/ign-base?layer=IGNBaseTodo&style=default' +
  '&tilematrixset=GoogleMapsCompatible&Service=WMTS&Request=GetTile&Version=1.0.0' +
  '&Format=image/png&TileMatrix={z}&TileCol={x}&TileRow={y}'
// Also credits the road geometry used for the closures (data/SOURCES.md)
const ATTRIBUTION = 'CC BY 4.0 <a href="https://www.scne.es">scne.es</a> · IGR-RT 2026'

// Tooltip from plain text lines: Leaflet would read a string as HTML, and codes or custom types are typed by people
function textTooltip(lines: string[]) {
  const element = document.createElement('div')
  lines.forEach((line, index) => {
    if (index > 0) element.append(document.createElement('br'))
    element.append(line)
  })
  return element
}

// The line pattern states the verification; color only reinforces it
const CLOSURE_STYLES: Record<RoadClosure['verification_status'], L.PolylineOptions> = {
  unverified: { color: '#b35c00', weight: 5, dashArray: '10 10' },
  confirmed: { color: '#a3261b', weight: 7 },
  dismissed: { color: '#5c6a66', weight: 4, dashArray: '1 9' },
}

type Props = {
  closures: RoadClosure[]
  incidents: Incident[]
  calls: Call[]
  selectedCallId: number | null
  selectedId: number | null
  onSelect: (id: number) => void
  placing: boolean
  onPlace: (lat: number, lon: number) => void
  roads: Road[] | null // the roads to choose from while a closure is being traced
  closureStart: Point | null
  onClosurePoint: (point: Point) => void
}

// The marker states its verification with its border style, not only its color (see index.css)
function incidentIcon(incident: Incident, selected: boolean, vehicles: number) {
  const classes = ['incident-marker', `is-${incident.verification_status}`]
  if (incident.closed_at) classes.push('is-closed')
  if (selected) classes.push('is-selected')
  const size = selected ? 40 : 32
  return L.divIcon({
    className: '',
    html:
      `<span class="${classes.join(' ')}"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true">` +
      `<path d="${SHAPES[EVENT_ICON[incident.event_type]]}"/></svg>${vehicles ? `<b>${vehicles}</b>` : ''}</span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  })
}

export function JilocaMap({ closures, incidents, calls, selectedCallId, selectedId, onSelect, placing, onPlace, roads, closureStart, onClosurePoint }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)
  const { bases, municipalities, localities } = useReference()
  const assignments = useAssignments()

  // The map is created once; each kind of point has its own layer below
  useEffect(() => {
    const map = L.map(containerRef.current!).setView([40.9, -1.3], 10)
    L.tileLayer(TILE_URL, { attribution: ATTRIBUTION, maxZoom: 18 }).addTo(map)
    mapRef.current = map
    // Removing the map on unmount avoids "already initialized" errors
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // Villages, towns and bases: redrawn when they arrive from the API (once)
  useEffect(() => {
    const map = mapRef.current!
    const layer = L.layerGroup().addTo(map)
    // Villages go first so they stay under the towns. A small hollow ring, not only another color
    for (const village of localities) {
      L.circleMarker([village.lat, village.lon], {
        radius: 4,
        color: '#17403a',
        weight: 2,
        fillColor: '#ffffff',
        fillOpacity: 1,
      })
        .bindTooltip(textTooltip([village.name, `Pedanía de ${village.municipality}`]), { direction: 'top' })
        .addTo(layer)
    }

    for (const town of municipalities) {
      L.circleMarker([town.lat, town.lon], {
        radius: 6,
        color: '#ffffff',
        weight: 2,
        fillColor: '#17403a',
        fillOpacity: 1,
      })
        .bindTooltip(textTooltip([town.name]), { direction: 'top' })
        .addTo(layer)
    }

    // Bases are drawn last so they stay above the town dots
    for (const base of bases) {
      L.circleMarker([base.lat, base.lon], {
        radius: 9,
        color: '#17403a',
        weight: 3,
        fillColor: '#f6c026',
        fillOpacity: 1,
      })
        .bindTooltip(textTooltip([base.name]), { direction: 'top' })
        .addTo(layer)
    }

    const points = [...municipalities, ...bases]
    if (points.length > 0) {
      map.fitBounds(
        L.latLngBounds(points.map((point) => [point.lat, point.lon])),
        { padding: [24, 24] },
      )
    }
    return () => {
      layer.remove()
    }
  }, [bases, municipalities, localities])

  // Road closures drawn over their segment; the ones without a segment only appear in the list
  useEffect(() => {
    const layer = L.layerGroup().addTo(mapRef.current!)
    for (const closure of closures) {
      if (!closure.segment) continue
      // GeoJSON is [lon, lat] and Leaflet wants [lat, lon]
      const points = closure.segment.coordinates.map(([lon, lat]): [number, number] => [lat, lon])
      const title = `Corte de carretera · ${VERIFICATION_LABELS[closure.verification_status]}`
      L.polyline(points, { ...CLOSURE_STYLES[closure.verification_status], lineCap: 'round' })
        .bindTooltip(textTooltip([title, closure.description]), { sticky: true })
        .addTo(layer)
    }
    return () => {
      layer.remove()
    }
  }, [closures])

  // Recent calls at the caller's position. Calls from the exact same point share one dot with a count:
  // positions are the data's, never spread or moved
  useEffect(() => {
    const layer = L.layerGroup().addTo(mapRef.current!)
    const groups = new Map<string, Call[]>()
    for (const call of calls) {
      if (call.caller_lat === null || call.caller_lon === null || !isRecent(call)) continue
      const key = `${call.caller_lat},${call.caller_lon}`
      groups.set(key, [...(groups.get(key) ?? []), call])
    }
    for (const group of groups.values()) {
      const selected = group.some((call) => call.id === selectedCallId)
      const count = group.length > 1 ? `<b>${group.length}</b>` : ''
      L.marker([group[0].caller_lat!, group[0].caller_lon!], {
        icon: L.divIcon({
          className: '',
          html:
            `<span class="call-marker${selected ? ' is-selected' : ''}"><svg class="icon" viewBox="0 0 24 24" ` +
            `aria-hidden="true"><path d="${SHAPES.phone}"/></svg>${count}</span>`,
          iconSize: [24, 24],
          iconAnchor: [12, 12],
        }),
        zIndexOffset: selected ? 500 : -500, // under the incidents unless selected
      })
        .bindTooltip(textTooltip(group.map((call) => `${call.code} · ${callTime(call)}`)), { direction: 'top' })
        .addTo(layer)
    }
    return () => {
      layer.remove()
    }
  }, [calls, selectedCallId])

  // Incidents: above towns and bases (markers live in their own pane)
  useEffect(() => {
    const layer = L.layerGroup().addTo(mapRef.current!)
    for (const incident of incidents) {
      if (incident.lat === null || incident.lon === null) continue // not located: list only
      const state = incident.closed_at ? 'Cerrado' : VERIFICATION_LABELS[incident.verification_status]
      // Vehicles have no position of their own: the marker only counts those sent here
      const vehicles = assignments.filter((item) => item.incident_id === incident.id).length
      const lines = [`${incident.code} · ${incidentTitle(incident)} · ${state}`]
      if (vehicles) lines.push(`Medios asignados: ${vehicles}`)
      if (incident.origin === 'ai') lines.push('Propuesto por IA · posición estimada')
      // An estimated zone: dashed circle, so it does not read as an exact or confirmed position
      if (incident.radius_m) {
        lines.push(`Zona de unos ${(incident.radius_m / 1000).toLocaleString('es-ES')} km de radio`)
        L.circle([incident.lat, incident.lon], {
          radius: incident.radius_m,
          className: 'incident-zone',
          dashArray: '6 6',
          interactive: false,
        }).addTo(layer)
      }
      L.marker([incident.lat, incident.lon], {
        icon: incidentIcon(incident, incident.id === selectedId, vehicles),
        zIndexOffset: incident.id === selectedId ? 1000 : 0,
      })
        .bindTooltip(textTooltip(lines), { direction: 'top' })
        .on('click', () => onSelect(incident.id))
        .addTo(layer)
    }
    return () => {
      layer.remove()
    }
  }, [incidents, assignments, selectedId, onSelect])

  // Tracing a closure: show the roads and take the clicks on the map
  useEffect(() => {
    const map = mapRef.current!
    if (!roads) return
    const layer = L.layerGroup().addTo(map)
    for (const road of roads) {
      const lines = road.lines.map((line) => line.map(([lon, lat]): [number, number] => [lat, lon]))
      L.polyline(lines, { color: '#2b5f9e', weight: 3, opacity: 0.7 })
        .bindTooltip(textTooltip([road.ref]), { sticky: true })
        .addTo(layer)
    }
    const container = map.getContainer()
    container.classList.add('is-placing')
    const pick = (event: L.LeafletMouseEvent) => onClosurePoint([event.latlng.lng, event.latlng.lat])
    map.on('click', pick)
    return () => {
      layer.remove()
      container.classList.remove('is-placing')
      map.off('click', pick)
    }
  }, [roads, onClosurePoint])

  // Where the stretch starts, until the second point is chosen
  useEffect(() => {
    if (!closureStart) return
    const marker = L.circleMarker([closureStart[1], closureStart[0]], { radius: 8, color: '#a3261b', weight: 3 })
    marker.addTo(mapRef.current!)
    return () => {
      marker.remove()
    }
  }, [closureStart])

  // Placing a new incident: the next click on the map gives its point
  useEffect(() => {
    const map = mapRef.current!
    if (!placing) return
    const container = map.getContainer()
    container.classList.add('is-placing')
    const place = (event: L.LeafletMouseEvent) => onPlace(event.latlng.lat, event.latlng.lng)
    map.on('click', place)
    return () => {
      container.classList.remove('is-placing')
      map.off('click', place)
    }
  }, [placing, onPlace])

  return (
    <div
      ref={containerRef}
      className="map"
      role="region"
      aria-label="Mapa de los municipios del Jiloca, las bases de emergencia, los incidentes, las llamadas y los cortes de carretera"
    />
  )
}
