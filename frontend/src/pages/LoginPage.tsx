import { useState } from 'react'
import { Navigate, useLocation } from 'react-router'
import { SimulationBanner } from '../components/SimulationBanner'
import { login, useSession } from '../data/session'

export function LoginPage() {
  const { user } = useSession()
  const location = useLocation()
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  // Back to the page the person wanted before being sent here
  if (user) return <Navigate to={location.state?.from ?? '/inventory'} replace />

  return (
    <>
      <header className="app-header">
        <SimulationBanner />
      </header>
      <main className="login">
        <h1>Centro de emergencias del Jiloca</h1>
        <p className="lead">Inicia sesión para continuar.</p>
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
      </main>
    </>
  )
}
