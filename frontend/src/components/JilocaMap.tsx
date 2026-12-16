import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef } from 'react'
import { municipalities } from '../data/municipalities'

// IGN base map (WMTS service, no API key). The attribution is mandatory.
const TILE_URL =
  'https://www.ign.es/wmts/ign-base?layer=IGNBaseTodo&style=default' +
  '&tilematrixset=GoogleMapsCompatible&Service=WMTS&Request=GetTile&Version=1.0.0' +
  '&Format=image/png&TileMatrix={z}&TileCol={x}&TileRow={y}'
const ATTRIBUTION = 'CC BY 4.0 <a href="https://www.scne.es">scne.es</a>'

export function JilocaMap() {
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const map = L.map(containerRef.current!)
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

    map.fitBounds(
      L.latLngBounds(municipalities.map((town) => [town.lat, town.lon])),
      { padding: [24, 24] },
    )

    // Removing the map on unmount avoids "already initialized" errors
    return () => {
      map.remove()
    }
  }, [])

  return (
    <div
      ref={containerRef}
      className="map"
      role="region"
      aria-label="Mapa de los municipios de la comarca del Jiloca"
    />
  )
}
