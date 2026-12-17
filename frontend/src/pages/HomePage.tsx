import { Link } from 'react-router'
import { Landscape } from '../components/Landscape'
import { useIncidents, useIncidentsError } from '../data/incidents'
import { isFree, useVehicles, useVehiclesError } from '../data/vehicles'

export function HomePage() {
  const vehicles = useVehicles()
  const incidents = useIncidents()
  const vehiclesError = useVehiclesError()
  const incidentsError = useIncidentsError()
  const error = vehiclesError ?? incidentsError

  const free = vehicles.filter(isFree).length
  const deployed = vehicles.filter((v) => ['en_route', 'on_scene', 'returning'].includes(v.status)).length
  // The store may also hold closed incidents if the map asked for them
  const open = incidents.filter((i) => i.closed_at === null && i.verification_status !== 'dismissed')
  const confirmed = open.filter((i) => i.verification_status === 'confirmed').length
  // Vehicles load after login; a dash is better than a false zero
  const known = vehicles.length > 0

  return (
    <div className="home">
      <Landscape />
      <div className="home-intro">
        <h1>Ver el territorio antes de decidir</h1>
        <p>Focos y medios de los 40 municipios del Jiloca en un mismo sitio.</p>
        <div className="home-actions">
          <Link className="home-button is-main" to="/map">
            Abrir el mapa
          </Link>
          <Link className="home-button" to="/inventory">
            Ver inventario
          </Link>
        </div>
      </div>
      <div className="home-cards">
        {error && (
          <p className="home-error" role="alert">
            {error}
          </p>
        )}
        <section className="home-card">
          <h2>Vehículos libres</h2>
          <p className="home-number">
            {known ? free : '–'}
            {known && <span> de {vehicles.length}</span>}
          </p>
        </section>
        <section className="home-card">
          <h2>Vehículos desplegados</h2>
          <p className="home-number">{known ? deployed : '–'}</p>
        </section>
        <section className="home-card is-wide">
          <h2>Incidentes abiertos</h2>
          <p className="home-number">{open.length}</p>
          <ul>
            <li className="is-confirmed">
              {confirmed} {confirmed === 1 ? 'confirmado' : 'confirmados'}
            </li>
            <li>{open.length - confirmed} sin comprobar</li>
          </ul>
        </section>
      </div>
    </div>
  )
}
