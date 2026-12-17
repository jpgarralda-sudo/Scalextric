import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef } from 'react'
import { useReference } from '../data/reference'
import { incidentTitle, VERIFICATION_LABELS, type Incident } from '../types/incidents'
import { EVENT_ICON, SHAPES } from './iconShapes'

// IGN base map (WMTS service, no API key). The attribution is mandatory.
const TILE_URL =
  'https://www.ign.es/wmts/ign-base?layer=IGNBaseTodo&style=default' +
  '&tilematrixset=GoogleMapsCompatible&Service=WMTS&Request=GetTile&Version=1.0.0' +
  '&Format=image/png&TileMatrix={z}&TileCol={x}&TileRow={y}'
const ATTRIBUTION = 'CC BY 4.0 <a href="https://www.scne.es">scne.es</a>'

type Props = {
  incidents: Incident[]
  selectedId: number | null
  onSelect: (id: number) => void
  placing: boolean
  onPlace: (lat: number, lon: number) => void
}

// The marker states its verification with its border style, not only its color (see index.css)
function incidentIcon(incident: Incident, selected: boolean) {
  const classes = ['incident-marker', `is-${incident.verification_status}`]
  if (incident.closed_at) classes.push('is-closed')
  if (selected) classes.push('is-selected')
  const size = selected ? 40 : 32
  return L.divIcon({
    className: '',
    html:
      `<span class="${classes.join(' ')}"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true">` +
      `<path d="${SHAPES[EVENT_ICON[incident.event_type]]}"/></svg></span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  })
}

export function JilocaMap({ incidents, selectedId, onSelect, placing, onPlace }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)
  const { bases, municipalities } = useReference()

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

  // Towns and bases: redrawn when they arrive from the API (once)
  useEffect(() => {
    const map = mapRef.current!
    const layer = L.layerGroup().addTo(map)
    for (const town of municipalities) {
      L.circleMarker([town.lat, town.lon], {
        radius: 6,
        color: '#ffffff',
        weight: 2,
        fillColor: '#17403a',
        fillOpacity: 1,
      })
        .bindTooltip(town.name, { direction: 'top' })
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
        .bindTooltip(base.name, { direction: 'top' })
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
  }, [bases, municipalities])

  // Incidents: above towns and bases (markers live in their own pane)
  useEffect(() => {
    const layer = L.layerGroup().addTo(mapRef.current!)
    for (const incident of incidents) {
      if (incident.lat === null || incident.lon === null) continue // not located: list only
      const state = incident.closed_at ? 'Cerrado' : VERIFICATION_LABELS[incident.verification_status]
      L.marker([incident.lat, incident.lon], {
        icon: incidentIcon(incident, incident.id === selectedId),
        zIndexOffset: incident.id === selectedId ? 1000 : 0,
      })
        .bindTooltip(`${incident.code} · ${incidentTitle(incident)} · ${state}`, { direction: 'top' })
        .on('click', () => onSelect(incident.id))
        .addTo(layer)
    }
    return () => {
      layer.remove()
    }
  }, [incidents, selectedId, onSelect])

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
      aria-label="Mapa de los municipios del Jiloca, las bases de emergencia y los incidentes"
    />
  )
}
