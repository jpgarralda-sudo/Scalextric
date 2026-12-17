import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Navigate } from 'react-router'
import { ResourceAdmin, type Column, type Toggle } from '../components/ResourceAdmin'
import {
  createBase,
  createEquipment,
  createMaintenance,
  createPersonnel,
  createUser,
  createVehicle,
  listAdminBases,
  listAdminEquipment,
  listAdminPersonnel,
  listAdminVehicles,
  listMaintenance,
  listAudit,
  seedCalls,
  listUsers,
  setPassword,
  updateBase,
  updateEquipment,
  updateMaintenance,
  updatePersonnel,
  updateUser,
  updateVehicle,
} from '../data/admin'
import { loadCalls } from '../data/calls'
import { loadReference, useReference } from '../data/reference'
import { useSession } from '../data/session'
import { loadVehicles, useVehicles } from '../data/vehicles'
import { STATUS_LABELS, type AdminBase, type AdminEquipment, type AdminPerson, type AdminUser, type AdminVehicle, type AuditEntry, type MaintenanceRecord } from '../types/inventory'

const ACTIONS: Record<string, string> = {
  'vehicle.status_changed': 'Cambio de estado de vehículo',
  'auth.login': 'Inicio de sesión',
  'auth.logout': 'Cierre de sesión',
  'auth.login_failed': 'Intento de acceso fallido',
  'auth.login_blocked': 'Intento de acceso bloqueado',
  'user.created': 'Alta de usuario',
  'user.updated': 'Edición de usuario',
  'user.password_changed': 'Cambio de contraseña',
  'base.created': 'Alta de base',
  'base.updated': 'Edición de base',
  'base.retired': 'Base retirada',
  'base.restored': 'Base recuperada',
  'vehicle.created': 'Alta de vehículo',
  'vehicle.updated': 'Edición de vehículo',
  'vehicle.retired': 'Vehículo retirado',
  'vehicle.restored': 'Vehículo recuperado',
  'personnel.created': 'Alta de personal',
  'personnel.updated': 'Edición de personal',
  'personnel.retired': 'Personal retirado',
  'personnel.restored': 'Personal recuperado',
  'equipment.created': 'Alta de material',
  'equipment.updated': 'Edición de material',
  'equipment.movement': 'Movimiento de material',
  'equipment.retired': 'Material retirado',
  'equipment.restored': 'Material recuperado',
  'maintenance.created': 'Alta de parte',
  'maintenance.updated': 'Edición de parte',
  'maintenance.closed': 'Parte cerrado',
  'maintenance.reopened': 'Parte reabierto',
  'assignment.created': 'Medio enviado',
  'assignment.released': 'Medio liberado',
}
const ENTITIES: Record<string, string> = { vehicle: 'Vehículo', user: 'Usuario', base: 'Base', personnel: 'Personal', equipment: 'Material', maintenance: 'Mantenimiento', assignment: 'Asignación' }
const DETAIL_KEYS: Record<string, string> = { from: 'de', to: 'a', municipality_code: 'municipio', incident_id: 'incidente', vehicle_id: 'vehículo' }

const BASE_COLUMNS: Column<AdminBase>[] = [
  { label: 'Nombre', value: (b) => b.name },
  { label: 'Municipio', value: (b) => b.municipality_code ?? 'Fuera del Jiloca' },
  { label: 'Posición', value: (b) => `${b.lat}, ${b.lon}` },
]

const VEHICLE_COLUMNS: Column<AdminVehicle>[] = [
  { label: 'Indicativo', value: (v) => v.call_sign },
  { label: 'Tipo', value: (v) => v.type },
  { label: 'Dotación', value: (v) => `${v.crew_count} de ${v.min_crew}` },
  { label: 'Agua', value: (v) => `${v.water_capacity_l} L` },
  { label: 'Combustible', value: (v) => `${v.fuel_percent} %` },
]

const today = () => new Date().toLocaleDateString('sv') // YYYY-MM-DD, local time

const EQUIPMENT_COLUMNS: Column<AdminEquipment>[] = [
  { label: 'Tipo', value: (e) => e.type },
  {
    label: 'Disponibles',
    value: (e) => `${e.available_quantity} de ${e.total_quantity}${e.below_minimum ? ' (por debajo del mínimo)' : ''}`,
  },
  { label: 'Mínimo', value: (e) => e.min_recommended },
  { label: 'Ubicación', value: (e) => e.location },
  {
    label: 'Revisión',
    value: (e) => (e.check_due_date === null ? 'Sin fecha'
      : `${e.check_due_date}${e.check_due_date < today() ? ' (caducada)' : ''}`),
  },
]

const KINDS = { preventive: 'Revisión', breakdown: 'Avería' }

const CLOSE: Toggle = {
  key: 'closed_at',
  send: 'closed',
  states: ['Abierto', 'Cerrado'],
  actions: ['Cerrar', 'Reabrir'],
  done: ['reabierto', 'cerrado'],
  caption: 'Una avería abierta o una ITV caducada (la del parte más reciente que la tenga) impiden enviar el vehículo.',
}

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
// Empty means no reason: the field is optional
const reasonOf = (form: FormData) => String(form.get('reason') ?? '').trim() || undefined

function ReasonField({ id }: { id: string }) {
  return (
    <>
      <label htmlFor={id}>Motivo (opcional, queda en el registro)</label>
      <input id={id} name="reason" maxLength={500} autoComplete="off" />
    </>
  )
}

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
    const reason = reasonOf(form)
    if (user) {
      run(() => updateUser(user.id, { ...fields, reason }), `Usuario ${user.username} actualizado.`)
    } else {
      const username = String(form.get('username'))
      run(() => createUser({ ...fields, username, password: String(form.get('password')), reason }), `Usuario ${username} creado.`)
    }
  }

  function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const password = String(form.get('new_password'))
    run(() => setPassword(user!.id, password, reasonOf(form)), `Contraseña de ${user!.username} cambiada. Sus sesiones abiertas se han cerrado.`)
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
        <ReasonField id="user_reason" />
        <button type="submit" disabled={busy}>{user ? 'Guardar cambios' : 'Crear usuario'}</button>
      </form>

      {user && (
        <form onSubmit={changePassword}>
          <label htmlFor="new_password">Nueva contraseña (8 caracteres como mínimo)</label>
          <input id="new_password" name="new_password" type="password" minLength={8} maxLength={256} required autoComplete="new-password" />
          <ReasonField id="password_reason" />
          <button type="submit" disabled={busy}>Cambiar contraseña</button>
        </form>
      )}
      <Feedback error={error} done={null} />
    </div>
  )
}

// Loads the scripted test calls; asks first, with an optional reason like every admin action
function TestCalls({ onChanged }: { onChanged: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function confirm(event: FormEvent<HTMLFormElement>) {
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null
    if (button?.value !== 'confirm') return // method="dialog" closes it either way
    const reason = reasonOf(new FormData(event.currentTarget))
    event.currentTarget.reset()
    setBusy(true)
    setError(null)
    setDone(null)
    try {
      const { count } = await seedCalls(reason)
      setDone(`Se han cargado ${count} llamadas.`)
      loadCalls()
      onChanged()
    } catch (cause) {
      setError((cause as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="admin-section" aria-labelledby="calls-seed-title">
      <h2 id="calls-seed-title">Llamadas de prueba</h2>
      <p>Carga las 20 llamadas ficticias del guion, con la última a la hora actual.</p>
      <button type="button" disabled={busy} onClick={() => dialogRef.current?.showModal()}>
        Cargar llamadas de prueba
      </button>
      <Feedback error={error} done={done} />
      <dialog ref={dialogRef} aria-labelledby="calls-seed-confirm">
        <form method="dialog" onSubmit={confirm}>
          <h1 id="calls-seed-confirm">¿Cargar las 20 llamadas de prueba?</h1>
          <label htmlFor="calls-seed-reason">Motivo (opcional, queda en el registro)</label>
          <input id="calls-seed-reason" name="reason" maxLength={500} autoComplete="off" autoFocus />
          <div className="row-actions">
            <button value="cancel" formNoValidate>Cancelar</button>
            <button value="confirm">Cargar</button>
          </div>
        </form>
      </dialog>
    </section>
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
  const { bases, municipalities } = useReference()
  const vehicles = useVehicles() // in use only: the ones a person can be assigned to

  // After an admin change: the inventory, the map and the audit log show it at once
  const refreshAll = useCallback(() => {
    loadVehicles()
    loadReference()
    setVersion((v) => v + 1)
  }, [])

  const load = useCallback(() => {
    listUsers().then(setUsers, (cause: Error) => setError(cause.message))
  }, [])

  useEffect(load, [load])

  // The server checks it too (403); this only avoids showing an empty page
  if (!me?.is_admin) return <Navigate to="/inventory" replace />

  return (
    <div className="admin">
      <h1>Administración</h1>
      <p className="lead">Usuarios, servicios y recursos de la plataforma, y registro de acciones.</p>
      {/* Not a <nav>: the header's tab styles apply to every nav element */}
      <div className="admin-index" role="navigation" aria-label="Apartados de administración">
        <a href="#users-title">Usuarios</a> · <a href="#bases-title">Bases</a> ·{' '}
        <a href="#vehicles-title">Vehículos</a> · <a href="#personnel-title">Personal</a> ·{' '}
        <a href="#equipment-title">Material</a> ·{' '}
        <a href="#maintenance-title">Mantenimiento</a> ·{' '}
        <a href="#calls-seed-title">Llamadas de prueba</a> ·{' '}
        <a href="#audit-title">Registro</a>
      </div>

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

      <ResourceAdmin<AdminBase>
        id="bases-title"
        title="Bases"
        noun="una base"
        name={(b) => b.name}
        columns={BASE_COLUMNS}
        fields={[
          { name: 'name', label: 'Nombre', type: 'text' },
          {
            name: 'municipality_code',
            label: 'Municipio (Ninguno si está fuera del Jiloca)',
            type: 'select',
            optional: true,
            options: municipalities.map((m) => ({ value: m.ine_code, label: m.name })),
          },
          { name: 'lat', label: 'Latitud (la escribe una persona, por ejemplo 40.913903)', type: 'number', step: 'any', min: -90, max: 90 },
          { name: 'lon', label: 'Longitud (por ejemplo -1.295167)', type: 'number', step: 'any', min: -180, max: 180 },
        ]}
        load={listAdminBases}
        create={createBase}
        update={updateBase}
        onChanged={refreshAll}
      />

      <ResourceAdmin<AdminVehicle>
        id="vehicles-title"
        title="Vehículos"
        noun="un vehículo"
        name={(v) => v.call_sign}
        columns={[...VEHICLE_COLUMNS, { label: 'Base', value: (v) => bases.find((b) => b.id === v.base_id)?.name ?? 'Base retirada' }]}
        fields={[
          { name: 'call_sign', label: 'Indicativo (ficticio, por ejemplo SIM-CA-BUL)', type: 'text' },
          { name: 'type', label: 'Tipo', type: 'text' },
          { name: 'min_crew', label: 'Dotación mínima (personas)', type: 'number', min: 1, max: 20 },
          { name: 'water_capacity_l', label: 'Agua (litros)', type: 'number', min: 0, max: 100000 },
          { name: 'fuel_percent', label: 'Combustible (%)', type: 'number', min: 0, max: 100 },
          { name: 'base_id', label: 'Base', type: 'select', options: bases.map((b) => ({ value: b.id, label: b.name })) },
        ]}
        load={listAdminVehicles}
        create={createVehicle}
        update={updateVehicle}
        onChanged={refreshAll}
      />

      <ResourceAdmin<AdminPerson>
        id="personnel-title"
        title="Personal"
        noun="una persona"
        name={(p) => p.call_sign}
        columns={[
          { label: 'Indicativo', value: (p) => p.call_sign },
          { label: 'Función', value: (p) => p.role },
          { label: 'Turno', value: (p) => p.shift },
          { label: 'Base', value: (p) => bases.find((b) => b.id === p.base_id)?.name ?? 'Base retirada' },
          { label: 'Vehículo', value: (p) => (p.vehicle_id === null ? 'Ninguno'
            : vehicles.find((v) => v.id === p.vehicle_id)?.call_sign ?? 'Vehículo retirado') },
          { label: 'Situación', value: (p) => STATUS_LABELS[p.status] },
        ]}
        fields={[
          { name: 'call_sign', label: 'Indicativo (ficticio, nunca un nombre real; por ejemplo SIM-P16)', type: 'text' },
          { name: 'role', label: 'Función (por ejemplo Bombero o Mando)', type: 'text' },
          { name: 'shift', label: 'Turno', type: 'text' },
          { name: 'base_id', label: 'Base', type: 'select', options: bases.map((b) => ({ value: b.id, label: b.name })) },
          {
            name: 'vehicle_id',
            label: 'Vehículo (de la misma base)',
            type: 'select',
            optional: true,
            options: vehicles.map((v) => ({
              value: v.id,
              label: `${v.call_sign} (${bases.find((b) => b.id === v.base_id)?.name ?? 'sin base'})`,
            })),
          },
        ]}
        load={listAdminPersonnel}
        create={createPersonnel}
        update={updatePersonnel}
        onChanged={refreshAll}
      />

      <ResourceAdmin<AdminEquipment>
        id="equipment-title"
        title="Material"
        noun="material"
        name={(e) => e.type}
        columns={EQUIPMENT_COLUMNS}
        fields={[
          { name: 'type', label: 'Tipo (por ejemplo Manguera 25 mm)', type: 'text' },
          { name: 'total_quantity', label: 'Unidades en total (las que están fuera no se tocan)', type: 'number', min: 0, max: 100000 },
          { name: 'min_recommended', label: 'Mínimo recomendado disponible', type: 'number', min: 0, max: 100000 },
          { name: 'location', label: 'Ubicación', type: 'text' },
          { name: 'check_due_date', label: 'Caducidad o próxima revisión', type: 'date', optional: true },
        ]}
        load={listAdminEquipment}
        create={createEquipment}
        update={updateEquipment}
        onChanged={refreshAll}
      />

      <ResourceAdmin<MaintenanceRecord>
        id="maintenance-title"
        title="Mantenimiento"
        noun="un parte"
        name={(m) => `el parte ${m.id}`}
        toggle={CLOSE}
        columns={[
          { label: 'Parte', value: (m) => m.id },
          { label: 'Vehículo', value: (m) => vehicles.find((v) => v.id === m.vehicle_id)?.call_sign ?? 'Vehículo retirado' },
          { label: 'Tipo', value: (m) => KINDS[m.kind] },
          { label: 'Abierto el', value: (m) => new Date(m.opened_at).toLocaleDateString('es-ES') },
          { label: 'Próxima revisión', value: (m) => m.next_check_date ?? '—' },
          { label: 'ITV hasta', value: (m) => m.itv_expiry_date ?? '—' },
          { label: 'Notas', value: (m) => m.notes ?? '' },
        ]}
        fields={[
          {
            name: 'vehicle_id',
            label: 'Vehículo',
            type: 'select',
            createOnly: true,
            options: vehicles.map((v) => ({ value: v.id, label: v.call_sign })),
          },
          { name: 'kind', label: 'Tipo', type: 'select', options: [
            { value: 'breakdown', label: 'Avería (bloquea el vehículo mientras esté abierta)' },
            { value: 'preventive', label: 'Revisión' },
          ] },
          { name: 'notes', label: 'Notas', type: 'text', optional: true },
          { name: 'next_check_date', label: 'Próxima revisión', type: 'date', optional: true },
          { name: 'itv_expiry_date', label: 'ITV válida hasta', type: 'date', optional: true },
        ]}
        load={listMaintenance}
        create={createMaintenance}
        update={updateMaintenance}
        onChanged={refreshAll}
      />

      <TestCalls onChanged={refreshAll} />

      <AuditLog users={users} version={version} />
    </div>
  )
}
