import { useCallback, useState } from 'react'
import { IncidentPanel } from '../components/IncidentPanel'
import { JilocaMap } from '../components/JilocaMap'
import { SectionList, type Section } from '../components/SectionList'
import { useIncidents } from '../data/incidents'
import { useReference } from '../data/reference'

const SECTIONS: Section[] = [
  { icon: 'phone', title: 'Llamadas', description: 'Avisos recibidos y desde dónde se hacen.' },
  { icon: 'road', title: 'Cortes de carretera', description: 'Tramos afectados y su verificación.' },
  { icon: 'truck', title: 'Medios desplegados', description: 'Dónde está cada medio y en qué estado.' },
]

export function MapPage() {
  const { municipalities, error } = useReference()
  const incidents = useIncidents()
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [placing, setPlacing] = useState(false)
  const [point, setPoint] = useState<{ lat: number; lon: number } | null>(null)

  // Stable callbacks, so the map does not redraw its markers on every render
  const select = useCallback((id: number | null) => setSelectedId(id), [])
  const place = useCallback((lat: number, lon: number) => {
    setPlacing(false)
    setPoint({ lat, lon })
  }, [])

  return (
    <>
      <h1>Mapa</h1>
      <p className="lead">Qué está pasando sobre el terreno.</p>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      <div className="map-layout">
        <div>
          <JilocaMap
            incidents={incidents}
            selectedId={selectedId}
            onSelect={select}
            placing={placing}
            onPlace={place}
          />
          <p className="map-summary">
            {municipalities.length} municipios del Jiloca. En amarillo, las bases (posición aproximada). Los
            incidentes llevan el icono de su tipo: borde discontinuo si están sin comprobar, continuo si están
            confirmados. Pasa el ratón o toca un punto para ver su nombre.
          </p>
        </div>
        <IncidentPanel selectedId={selectedId} onSelect={select} onNew={() => setPlacing(true)} placing={placing} />
      </div>
      {point && null /* the new incident form arrives in the next step */}
      <SectionList sections={SECTIONS} />
    </>
  )
}
