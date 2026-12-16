import { NavLink, Outlet } from 'react-router'
import { SimulationBanner } from './SimulationBanner'

export function Layout() {
  return (
    <>
      <header className="app-header">
        <SimulationBanner />
        <div className="app-bar">
          <span className="app-title">Centro de emergencias del Jiloca</span>
          <nav aria-label="Secciones">
            <NavLink to="/inventory">Inventario</NavLink>
            <NavLink to="/map">Mapa</NavLink>
          </nav>
        </div>
      </header>
      <main>
        <Outlet />
      </main>
    </>
  )
}