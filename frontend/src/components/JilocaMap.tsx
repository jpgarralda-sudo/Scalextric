import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef } from 'react'
import { useReference } from '../data/reference'

// IGN base map (WMTS service, no API key). The attribution is mandatory.
const TILE_URL =
  'https://www.ign.es/wmts/ign-base?layer=IGNBaseTodo&style=default' +
  '&tilematrixset=GoogleMapsCompatible&Service=WMTS&Request=GetTile&Version=1.0.0' +
  '&Format=image/png&TileMatrix={z}&TileCol={x}&TileRow={y}'
const ATTRIBUTION = 'CC BY 4.0 <a href="https://www.scne.es">scne.es</a>'

export function JilocaMap() {
  const containerRef = useRef<HTMLDivElement>(null)
  const { bases, municipalities } = useReference()

  // Rebuilt when the points arrive from the API (once)
  useEffect(() => {
    const map = L.map(containerRef.current!).setView([40.9, -1.3], 10)
    L.tileLayer(TILE_URL, { attribution: ATTRIBUTION, maxZoom: 18 }).addTo(map)

    for (const town of municipalities) {
      L.circleMarker([town.lat, town.lon], {
        radius: 6,
        color: '#ffffff',
        weight: 2,
        fillColor: '#17403a',
        fillOpacity: 1,
      })
        .bindTooltip(town.name, { direction: 'top' })
        .addTo(map)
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
        .addTo(map)
    }

    const points = [...municipalities, ...bases]
    if (points.length > 0) {
      map.fitBounds(
        L.latLngBounds(points.map((point) => [point.lat, point.lon])),
        { padding: [24, 24] },
      )
    }

    // Removing the map on unmount avoids "already initialized" errors
    return () => {
      map.remove()
    }
  }, [bases, municipalities])

  return (
    <div
      ref={containerRef}
      className="map"
      role="region"
      aria-label="Mapa de los municipios del Jiloca y de las bases de emergencia"
    />
  )
}
