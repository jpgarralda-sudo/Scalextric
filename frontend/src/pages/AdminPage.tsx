import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Navigate } from 'react-router'
import { createUser, listAudit, listUsers, setPassword, updateUser } from '../data/admin'
import { useSession } from '../data/session'
import type { AdminUser, AuditEntry } from '../types/inventory'

const ACTIONS: Record<string, string> = {
  'vehicle.status_changed': 'Cambio de estado de vehículo',
  'auth.login': 'Inicio de sesión',
  'auth.logout': 'Cierre de sesión',
  'auth.login_failed': 'Intento de acceso fallido',
  'auth.login_blocked': 'Intento de acceso bloqueado',
  'user.created': 'Alta de usuario',
  'user.updated': 'Edición de usuario',
  'user.password_changed': 'Cambio de contraseña',
}
const ENTITIES: Record<string, string> = { vehicle: 'Vehículo', user: 'Usuario' }
const DETAIL_KEYS: Record<string, string> = { from: 'de', to: 'a', municipality_code: 'municipio' }

const describeDetails = (details: AuditEntry['details']) =>
  Object.entries(details ?? {})
    .map(([key, value]) => `${DETAIL_KEYS[key] ?? key}: ${String(value)}`)
    .join(', ')

function Feedback({ error, done }: { error: string | null; done: string | null }) {
  if (error) return <p className="fleet-error" role="alert">{error}</p>
  if (done) return <p className="admin-done" role="status">{done}</p>
  return null
}

// Create when `user` is null, edit otherwise. Remounted (key) for each user
function UserForm({ user, isSelf, onSaved }: { user: AdminUser | null; isSelf: boolean; onSaved: (message: string) => void }) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<unknown>, message: string) {
    setBusy(true)
    setError(null)
    try {
      await action()
      onSaved(message)
    } catch (cause) {
      setError((cause as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const fields = {
      first_name: String(form.get('first_name')),
      last_name: String(form.get('last_name')),
      email: String(form.get('email')),
      is_admin: form.get('is_admin') === 'on',
      active: form.get('active') === 'on',
    }
    if (user) {
      run(() => updateUser(user.id, fields), `Usuario ${user.username} actualizado.`)
    } else {
      const username = String(form.get('username'))
      run(() => createUser({ ...fields, username, password: String(form.get('password')) }), `Usuario ${username} creado.`)
    }
  }

  function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const password = String(new FormData(event.currentTarget).get('new_password'))
    run(() => setPassword(user!.id, password), `Contraseña de ${user!.username} cambiada. Sus sesiones abiertas se han cerrado.`)
  }

  return (
    <div className="admin-form">
      <h3>{user ? `Editar ${user.username}` : 'Nuevo usuario'}</h3>
      <form onSubmit={save}>
        <label htmlFor="username">Usuario</label>
        <input id="username" name="username" defaultValue={user?.username} disabled={!!user} required
          autoComplete="off" autoCapitalize="none" spellCheck={false} />
        <label htmlFor="first_name">Nombre (ficticio)</label>
        <input id="first_name" name="first_name" defaultValue={user?.first_name} required autoComplete="off" />
        <label htmlFor="last_name">Apellido (ficticio)</label>
        <input id="last_name" name="last_name" defaultValue={user?.last_name} required autoComplete="off" />
        <label htmlFor="email">Correo (dominio reservado, como @example.com)</label>
        <input id="email" name="email" type="email" defaultValue={user?.email} required autoComplete="off" spellCheck={false} />
        {!user && (
          <>
            <label htmlFor="password">Contraseña (8 caracteres como mínimo)</label>
            <input id="password" name="password" type="password" minLength={8} maxLength={256} required autoComplete="new-password" />
          </>
        )}
        <label className="check">
          <input type="checkbox" name="is_admin" defaultChecked={user?.is_admin ?? false} disabled={isSelf} />
          Administrador
        </label>
        <label className="check">
          <input type="checkbox" name="active" defaultChecked={user?.active ?? true} disabled={isSelf} />
          Activo (puede iniciar sesión)
        </label>
        {/* Disabled boxes are not submitted: keep the own account's values */}
        {isSelf && (
          <>
            <input type="hidden" name="is_admin" value="on" />
            <input type="hidden" name="active" value="on" />
            <p className="fleet-note">No puedes desactivarte ni quitarte la administración a ti mismo.</p>
          </>
        )}
        <button type="submit" disabled={busy}>{user ? 'Guardar cambios' : 'Crear usuario'}</button>
      </form>

      {user && (
        <form onSubmit={changePassword}>
          <label htmlFor="new_password">Nueva contraseña (8 caracteres como mínimo)</label>
          <input id="new_password" name="new_password" type="password" minLength={8} maxLength={256} required autoComplete="new-password" />
          <button type="submit" disabled={busy}>Cambiar contraseña</button>
        </form>
      )}
      <Feedback error={error} done={null} />
    </div>
  )
}

function AuditLog({ users, version }: { users: AdminUser[]; version: number }) {
  const [actor, setActor] = useState('')
  const [rows, setRows] = useState<AuditEntry[]>([])
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    listAudit(actor).then(setRows, (cause: Error) => setError(cause.message))
  }, [actor])

  useEffect(load, [load, version])

  return (
    <section className="admin-section" aria-labelledby="audit-title">
      <h2 id="audit-title">Registro de acciones</h2>
      <div className="fleet-bar">
        <label>
          Usuario{' '}
          <select value={actor} onChange={(event) => setActor(event.target.value)}>
            <option value="">Todos</option>
            {users.map((user) => (
              <option key={user.id} value={user.username}>{user.username}</option>
            ))}
          </select>
        </label>
        <button type="button" onClick={load}>Actualizar</button>
      </div>
      <Feedback error={error} done={null} />
      <div className="table-wrap">
        <table>
          <caption>Las 200 acciones más recientes</caption>
          <thead>
            <tr>
              <th scope="col">Hora</th>
              <th scope="col">Autor</th>
              <th scope="col">Acción</th>
              <th scope="col">Sobre</th>
              <th scope="col">Detalles</th>
              <th scope="col">Motivo</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>{new Date(row.occurred_at).toLocaleString('es-ES', { dateStyle: 'short', timeStyle: 'medium' })}</td>
                <td>{row.actor}</td>
                <td>{ACTIONS[row.action] ?? row.action}</td>
                <td>{ENTITIES[row.entity_type] ?? row.entity_type} {row.entity_id ?? ''}</td>
                <td>{describeDetails(row.details)}</td>
                <td>{row.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && !error && <p className="fleet-note">No hay acciones registradas.</p>}
    </section>
  )
}

export function AdminPage() {
  const { user: me } = useSession()
  const [users, setUsers] = useState<AdminUser[]>([])
  const [editing, setEditing] = useState<AdminUser | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  const load = useCallback(() => {
    listUsers().then(setUsers, (cause: Error) => setError(cause.message))
  }, [])

  useEffect(load, [load])

  // The server checks it too (403); this only avoids showing an empty page
  if (!me?.is_admin) return <Navigate to="/inventory" replace />

  return (
    <div className="admin">
      <h1>Administración</h1>
      <p className="lead">Usuarios de la plataforma y registro de acciones.</p>

      <section className="admin-section" aria-labelledby="users-title">
        <h2 id="users-title">Usuarios</h2>
        <Feedback error={error} done={done} />
        <div className="table-wrap">
          <table>
            <caption>Todos los usuarios. No se borran: se desactivan.</caption>
            <thead>
              <tr>
                <th scope="col">Usuario</th>
                <th scope="col">Nombre</th>
                <th scope="col">Correo</th>
                <th scope="col">Tipo</th>
                <th scope="col">Estado</th>
                <th scope="col"><span className="visually-hidden">Acciones</span></th>
              </tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id}>
                  <td>{user.username}</td>
                  <td>{user.first_name} {user.last_name}</td>
                  <td>{user.email}</td>
                  <td>{user.is_admin ? 'Administrador' : 'Operador'}</td>
                  <td>{user.active ? 'Activo' : 'Desactivado'}</td>
                  <td>
                    <button type="button" onClick={() => { setEditing(user); setDone(null) }}>
                      Editar<span className="visually-hidden"> {user.username}</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {editing && (
          <button type="button" onClick={() => setEditing(null)}>Crear un usuario nuevo</button>
        )}
        <UserForm
          key={editing?.id ?? 'new'}
          user={editing}
          isSelf={editing?.id === me.id}
          onSaved={(message) => {
            setDone(message)
            setError(null)
            setEditing(null)
            setVersion((v) => v + 1)
            load()
          }}
        />
      </section>

      <AuditLog users={users} version={version} />
    </div>
  )
}
