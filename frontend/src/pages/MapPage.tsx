import { useCallback, useEffect, useState } from 'react'
import { CallPanel } from '../components/CallPanel'
import { IncidentForm } from '../components/IncidentForm'
import { IncidentPanel } from '../components/IncidentPanel'
import { JilocaMap } from '../components/JilocaMap'
import { SectionList, type Section } from '../components/SectionList'
import { loadCalls, useCalls } from '../data/calls'
import { useIncidents } from '../data/incidents'
import { useReference } from '../data/reference'
import type { Incident } from '../types/incidents'

const SECTIONS: Section[] = [
  { icon: 'road', title: 'Cortes de carretera', description: 'Tramos afectados y su verificación.' },
  { icon: 'truck', title: 'Medios desplegados', description: 'Dónde está cada medio y en qué estado.' },
]

export function MapPage() {
  const { municipalities, error } = useReference()
  const incidents = useIncidents()
  const calls = useCalls()
  const [selectedCallId, setSelectedCallId] = useState<number | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [placing, setPlacing] = useState(false)
  const [point, setPoint] = useState<{ lat: number; lon: number } | null>(null)

  // Stable callbacks, so the map does not redraw its markers on every render
  const select = useCallback((id: number | null) => setSelectedId(id), [])
  const place = useCallback((lat: number, lon: number) => {
    setPlacing(false)
    setPoint({ lat, lon })
  }, [])
  const done = useCallback((created: Incident | null) => {
    setPoint(null)
    if (created) setSelectedId(created.id)
  }, [])

  // Calls come and go with time: fetch them when the map opens and every minute while it stays open,
  // so a call leaves the map once it is 24 hours old
  useEffect(() => {
    loadCalls()
    const timer = setInterval(() => loadCalls(), 60_000)
    return () => clearInterval(timer)
  }, [])

  // A selected call that left the list (history hidden) is no longer selected
  const callId = calls.some((call) => call.id === selectedCallId) ? selectedCallId : null
  const selectCall = useCallback((id: number | null) => setSelectedCallId(id), [])

  // Esc leaves placing mode, like the Cancel button
  useEffect(() => {
    if (!placing) return
    const cancel = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setPlacing(false)
    }
    document.addEventListener('keydown', cancel)
    return () => document.removeEventListener('keydown', cancel)
  }, [placing])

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
          {placing && (
            <p className="placing-hint" role="status">
              Pulsa en el mapa donde está el incidente.
              <button type="button" onClick={() => setPlacing(false)}>
                Cancelar
              </button>
            </p>
          )}
          <JilocaMap
            incidents={incidents}
            calls={calls}
            selectedCallId={callId}
            selectedId={selectedId}
            onSelect={select}
            placing={placing}
            onPlace={place}
          />
          <p className="map-summary">
            {municipalities.length} municipios del Jiloca. En amarillo, las bases (posición aproximada). Los
            incidentes llevan el icono de su tipo: borde discontinuo si están sin comprobar, continuo si están
            confirmados. Los propuestos por IA tienen una posición estimada a partir de las llamadas; si es una zona, se
            dibuja con un círculo discontinuo. Los teléfonos son las llamadas de las últimas 24 horas, en la posición de quien llama (con un número si
            varias llegan del mismo punto). Pasa el ratón o toca un punto para ver su nombre.
          </p>
        </div>
        <div className="map-side">
          <IncidentPanel selectedId={selectedId} onSelect={select} onNew={() => setPlacing(true)} placing={placing} />
          <CallPanel incidents={incidents} selectedId={callId} onSelect={selectCall} />
        </div>
      </div>
      {point && <IncidentForm point={point} onDone={done} />}
      <SectionList sections={SECTIONS} />
    </>
  )
}
