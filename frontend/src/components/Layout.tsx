import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router'
import { logout, useSession } from '../data/session'
import { ContourLines } from './ContourLines'
import { Icon } from './Icon'
import { Logo } from './Logo'
import { SimulationBanner } from './SimulationBanner'
import { ThemeToggle } from './ThemeToggle'

export function Layout() {
  const { pathname } = useLocation()
  const { user } = useSession()
  const [logoutError, setLogoutError] = useState<string | null>(null)

  return (
    <>
      <header className="app-header">
        <SimulationBanner />
        <div className="app-bar">
          <ContourLines />
          <span className="app-title brand">
            <Logo />
            Vega Response
          </span>
          <nav aria-label="Secciones">
            <NavLink to="/" end>
              <Icon name="home" />
              Inicio
            </NavLink>
            <NavLink to="/inventory">
              <Icon name="inventory" />
              Inventario
            </NavLink>
            <NavLink to="/map">
              <Icon name="map" />
              Mapa
            </NavLink>
            {user?.is_admin && (
              <NavLink to="/admin">
                <Icon name="people" />
                Administración
              </NavLink>
            )}
          </nav>
          <div className="session">
            <span>
              {user?.first_name} {user?.last_name} ({user?.username})
            </span>
            <ThemeToggle />
            <button type="button" onClick={async () => setLogoutError(await logout())}>
              Cerrar sesión
            </button>
            {logoutError && <span role="alert">{logoutError}</span>}
          </div>
        </div>
      </header>
      {/* The key restarts the entry animation on every page change */}
      <main key={pathname}>
        <Outlet />
      </main>
    </>
  )
}
