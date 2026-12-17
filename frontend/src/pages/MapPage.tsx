import { useCallback, useEffect, useState } from 'react'
import { CallPanel } from '../components/CallPanel'
import { ClosureForm } from '../components/ClosureForm'
import { ClosurePanel } from '../components/ClosurePanel'
import { DeployedPanel } from '../components/DeployedPanel'
import { IncidentForm } from '../components/IncidentForm'
import { IncidentPanel } from '../components/IncidentPanel'
import { JilocaMap } from '../components/JilocaMap'
import { loadCalls, useCalls } from '../data/calls'
import { loadClosures, useClosures } from '../data/closures'
import { loadIncidents, useIncidents } from '../data/incidents'
import { useReference } from '../data/reference'
import { loadRoads } from '../data/roads'
import { nearRoads, trace, type Point, type Road, type Trace } from '../data/trace'
import { loadVehicles } from '../data/vehicles'
import type { Incident } from '../types/incidents'

export function MapPage() {
  const { error } = useReference()
  const incidents = useIncidents()
  const calls = useCalls()
  const { closures } = useClosures()
  const [selectedCallId, setSelectedCallId] = useState<number | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [placing, setPlacing] = useState(false)
  const [point, setPoint] = useState<{ lat: number; lon: number } | null>(null)

  // Tracing a road closure: roads shown, then a first and a second point on the same road
  const [roads, setRoads] = useState<Road[] | null>(null)
  const [start, setStart] = useState<Point | null>(null)
  const [stretch, setStretch] = useState<Trace | null>(null)
  const [hint, setHint] = useState<string | null>(null)

  const stopClosure = useCallback(() => {
    setRoads(null)
    setStart(null)
    setHint(null)
  }, [])
  const newClosure = async () => {
    setPlacing(false)
    try {
      setRoads(await loadRoads())
      setStart(null)
      setHint('Pulsa sobre una carretera donde EMPIEZA el corte.')
    } catch {
      setHint('No se han podido cargar las carreteras.')
    }
  }
  const closurePoint = useCallback(
    (point: Point) => {
      if (!roads) return
      if (!start) {
        if (nearRoads(roads, point).length === 0) return setHint('Ahí no hay carretera. Pulsa sobre una línea azul.')
        setStart(point)
        return setHint('Ahora pulsa en la misma carretera donde TERMINA el corte.')
      }
      const found = trace(roads, start, point)
      if (typeof found === 'string') return setHint(found)
      setStretch(found)
      stopClosure()
    },
    [roads, start, stopClosure],
  )
  const newIncident = () => {
    stopClosure()
    setPlacing(true)
  }
  const closureDone = useCallback(() => setStretch(null), [])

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

  // Calls, incidents, road closures and vehicles change without anyone clicking here: calls arrive, the backend groups
  // them every 20 s (AUTO_GROUP), someone else may move a vehicle, and a call leaves the map at 24 hours.
  useEffect(() => {
    const refresh = () => Promise.all([loadCalls(), loadIncidents(), loadClosures(), loadVehicles()])
    refresh()
    const timer = setInterval(refresh, 20_000)
    return () => clearInterval(timer)
  }, [])

  // A selected call that left the list (history hidden) is no longer selected
  const callId = calls.some((call) => call.id === selectedCallId) ? selectedCallId : null
  const selectCall = useCallback((id: number | null) => setSelectedCallId(id), [])

  // Esc leaves placing mode, like the Cancel button
  useEffect(() => {
    if (!placing && !roads) return
    const cancel = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setPlacing(false)
      stopClosure()
    }
    document.addEventListener('keydown', cancel)
    return () => document.removeEventListener('keydown', cancel)
  }, [placing, roads, stopClosure])

  return (
    <>
      <h1>Mapa</h1>
      <p className="lead">Qué está pasando sobre el terreno.</p>
      {error && (
        <p className="fleet-error" role="alert">
          {error}
        </p>
      )}
      {placing && (
        <p className="placing-hint" role="status">
          Pulsa en el mapa donde está el incidente.
          <button type="button" onClick={() => setPlacing(false)}>
            Cancelar
          </button>
        </p>
      )}
      {hint && (
        <p className="placing-hint" role="status">
          {hint}
          <button type="button" onClick={stopClosure}>
            Cancelar
          </button>
        </p>
      )}
      <div className="map-layout">
        <JilocaMap
          closures={closures}
          incidents={incidents}
          calls={calls}
          selectedCallId={callId}
          selectedId={selectedId}
          onSelect={select}
          placing={placing}
          onPlace={place}
          roads={roads}
          closureStart={start}
          onClosurePoint={closurePoint}
        />
        <div className="map-side">
          <IncidentPanel
            selectedId={selectedId}
            onSelect={select}
            onNew={newIncident}
            placing={placing}
            onNewClosure={newClosure}
            tracing={roads !== null}
          />
        </div>
      </div>
      <CallPanel incidents={incidents} selectedId={callId} onSelect={selectCall} />
      <ClosurePanel />
      <DeployedPanel onSelect={select} />
      {point && <IncidentForm point={point} onDone={done} />}
      {stretch && <ClosureForm stretch={stretch} onDone={closureDone} />}
    </>
  )
}
