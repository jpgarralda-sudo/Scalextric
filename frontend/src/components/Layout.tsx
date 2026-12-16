import { NavLink, Outlet, useLocation } from 'react-router'
import { ContourLines } from './ContourLines'
import { Icon } from './Icon'
import { SimulationBanner } from './SimulationBanner'

export function Layout() {
  const { pathname } = useLocation()

  return (
    <>
      <header className="app-header">
        <SimulationBanner />
        <div className="app-bar">
          <ContourLines />
          <span className="app-title">Centro de emergencias del Jiloca</span>
          <nav aria-label="Secciones">
            <NavLink to="/inventory">
              <Icon name="inventory" />
              Inventario
            </NavLink>
            <NavLink to="/map">
              <Icon name="map" />
              Mapa
            </NavLink>
          </nav>
        </div>
      </header>
      {/* The key restarts the entry animation on every page change */}
      <main key={pathname}>
        <Outlet />
      </main>
    </>
  )
}
