import { useState } from 'react'
import { Navigate, useLocation } from 'react-router'
import { Logo } from '../components/Logo'
import { SimulationBanner } from '../components/SimulationBanner'
import { ThemeToggle } from '../components/ThemeToggle'
import { TownMapBackdrop } from '../components/TownMapBackdrop'
import { login, useSession } from '../data/session'

export function LoginPage() {
  const { user } = useSession()
  const location = useLocation()
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  // Back to the page the person wanted before being sent here
  if (user) return <Navigate to={location.state?.from ?? '/'} replace />

  return (
    <div className="login-screen">
      <TownMapBackdrop />
      <SimulationBanner />
      <main className="login">
        <div className="login-card">
          <Logo size={64} />
          <h1>Vega Response</h1>
          <p className="lead">Centro de emergencias del Jiloca. Simulación</p>
          <form
            onSubmit={async (event) => {
              event.preventDefault()
              const form = new FormData(event.currentTarget)
              setSending(true)
              setError(await login(String(form.get('username')), String(form.get('password'))))
              setSending(false)
            }}
          >
            <label htmlFor="username">Usuario</label>
            <input
              id="username"
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              required
              autoFocus
            />
            <label htmlFor="current-password">Contraseña</label>
            <input
              id="current-password"
              name="password"
              type="password"
              autoComplete="current-password"
              enterKeyHint="done"
              required
            />
            {error && (
              <p className="fleet-error" role="alert">
                {error}
              </p>
            )}
            <button type="submit" disabled={sending}>
              {sending ? 'Entrando…' : 'Entrar'}
            </button>
          </form>
          <div className="login-theme-row">
            <ThemeToggle />
          </div>
        </div>
      </main>
    </div>
  )
}
