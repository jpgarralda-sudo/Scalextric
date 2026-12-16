import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'

// One admin section: a table of items (retired ones included) and a create/edit form.
// Nothing is deleted: "Retirar" takes an item out of use and "Recuperar" brings it back.

type Item = { id: number }

// The on/off button of each row: retire/restore by default, close/reopen for maintenance
export type Toggle = {
  key: string // timestamp field, empty while the item is in use (or open)
  send: string // boolean field the PATCH takes
  states: [string, string]
  actions: [string, string]
  done: [string, string]
  caption: string
}

const RETIRE: Toggle = {
  key: 'retired_at',
  send: 'retired',
  states: ['En uso', 'Retirado'],
  actions: ['Retirar', 'Recuperar'],
  done: ['recuperado', 'retirado'],
  caption: 'Los retirados no se pueden usar, pero se conservan con su historial.',
}

export type Field = {
  name: string
  label: string
  type: 'text' | 'number' | 'date' | 'select'
  optional?: boolean
  createOnly?: boolean // not shown nor sent when editing
  min?: number
  max?: number
  step?: string
  options?: { value: string | number; label: string }[]
}

export type Column<T> = { label: string; value: (item: T) => ReactNode }

type Props<T extends Item> = {
  id: string
  title: string
  noun: string // "la base", "el vehículo"
  name: (item: T) => string
  columns: Column<T>[]
  fields: Field[]
  load: () => Promise<T[]>
  create: (values: Record<string, unknown>) => Promise<T>
  update: (id: number, values: Record<string, unknown>) => Promise<T>
  onChanged: () => void
  toggle?: Toggle
}

function read(form: FormData, fields: Field[]) {
  const values: Record<string, unknown> = {}
  for (const field of fields) {
    const raw = String(form.get(field.name) ?? '')
    if (raw === '' && field.optional) {
      values[field.name] = null // clears it on an edit
      continue
    }
    const numeric = field.type === 'number' || field.options?.some((o) => typeof o.value === 'number')
    values[field.name] = numeric ? Number(raw) : raw
  }
  return values
}

export function ResourceAdmin<T extends Item>(props: Props<T>) {
  const { id, title, noun, name, columns, load, create, update, onChanged, toggle = RETIRE } = props
  const [items, setItems] = useState<T[]>([])
  const [editing, setEditing] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const fields = editing ? props.fields.filter((field) => !field.createOnly) : props.fields
  const confirmRef = useRef<HTMLDialogElement>(null)
  const [confirming, setConfirming] = useState<T | null>(null)
  const isOff = (item: T) => Boolean((item as Record<string, unknown>)[toggle.key])

  const reload = useCallback(() => {
    load().then(
      (list) => {
        setItems(list)
        setError(null)
      },
      (cause: Error) => setError(cause.message),
    )
  }, [load])

  useEffect(reload, [reload])

  async function run(action: () => Promise<T>, message: (saved: T) => string) {
    setBusy(true)
    setError(null)
    setDone(null)
    try {
      const saved = await action()
      setDone(message(saved))
      setEditing(null)
      reload()
      onChanged()
    } catch (cause) {
      setError((cause as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function confirm(event: FormEvent<HTMLFormElement>) {
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null
    const reason = String(new FormData(event.currentTarget).get('reason') ?? '').trim()
    const item = confirming
    event.currentTarget.reset()
    if (button?.value !== 'confirm' || !item) return // method="dialog" closes it either way
    run(() => update(item.id, { [toggle.send]: !isOff(item), ...(reason && { reason }) }),
      (saved) => `Se ha ${toggle.done[Number(isOff(saved))]} ${name(saved)}.`)
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = read(new FormData(event.currentTarget), fields)
    const reason = String(new FormData(event.currentTarget).get('reason') ?? '').trim()
    if (editing) {
      // Only what changed: an untouched base or vehicle that is now retired is not re-sent (and refused)
      const current = editing as Record<string, unknown>
      for (const key of Object.keys(values)) {
        if (String(values[key] ?? '') === String(current[key] ?? '')) delete values[key]
      }
    }
    if (reason) values.reason = reason // optional, kept in the audit log
    if (editing) run(() => update(editing.id, values), (saved) => `Se han guardado los cambios de ${name(saved)}.`)
    else run(() => create(values), (saved) => `Se ha dado de alta ${name(saved)}.`)
  }

  const formId = `${id}-form`
  return (
    <section className="admin-section" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {error && <p className="fleet-error" role="alert">{error}</p>}
      {done && <p className="admin-done" role="status">{done}</p>}
      <div className="table-wrap">
        <table>
          <caption>{toggle.caption}</caption>
          <thead>
            <tr>
              {columns.map((column) => <th scope="col" key={column.label}>{column.label}</th>)}
              <th scope="col">Estado</th>
              <th scope="col"><span className="visually-hidden">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id} data-retired={isOff(item) ? '' : undefined}>
                {columns.map((column) => <td key={column.label}>{column.value(item)}</td>)}
                <td>{toggle.states[Number(isOff(item))]}</td>
                <td className="row-actions">
                  <button type="button" disabled={busy} onClick={() => { setEditing(item); setDone(null) }}>
                    Editar<span className="visually-hidden"> {name(item)}</span>
                  </button>
                  <button type="button" disabled={busy}
                    onClick={() => {
                      setConfirming(item)
                      confirmRef.current?.showModal()
                    }}>
                    {toggle.actions[Number(isOff(item))]}<span className="visually-hidden"> {name(item)}</span>
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="admin-form">
        <h3>{editing ? `Editar ${name(editing)}` : `Dar de alta ${noun}`}</h3>
        {/* key: a fresh form (and default values) for each item */}
        <form key={editing?.id ?? 'new'} id={formId} onSubmit={save}>
          {fields.map((field) => {
            const fieldId = `${formId}-${field.name}`
            const current = editing ? String((editing as Record<string, unknown>)[field.name] ?? '') : undefined
            return (
              <div className="admin-field" key={field.name}>
                <label htmlFor={fieldId}>{field.label}</label>
                {field.type === 'select' ? (
                  <select id={fieldId} name={field.name} defaultValue={current ?? ''} required={!field.optional}>
                    {field.optional ? <option value="">Ninguno</option> : <option value="" disabled>Elige una opción</option>}
                    {field.options?.map((option) => (
                      <option key={option.value} value={option.value}>{option.label}</option>
                    ))}
                    {/* Options list what is in use; without this the browser would show (and save) another one */}
                    {current && !field.options?.some((option) => String(option.value) === current) && (
                      <option value={current}>Retirado (id {current})</option>
                    )}
                  </select>
                ) : (
                  <input id={fieldId} name={field.name} type={field.type} defaultValue={current}
                    required={!field.optional} min={field.min} max={field.max} step={field.step} autoComplete="off" />
                )}
              </div>
            )
          })}
          <div className="admin-field">
            <label htmlFor={`${formId}-reason`}>Motivo (opcional, queda en el registro)</label>
            <input id={`${formId}-reason`} name="reason" maxLength={500} autoComplete="off" />
          </div>
          <button type="submit" disabled={busy}>{editing ? 'Guardar cambios' : 'Dar de alta'}</button>
          {editing && <button type="button" onClick={() => setEditing(null)}>Cancelar</button>}
        </form>
      </div>

      {/* Retire/restore (or close/reopen) asks first, with an optional reason */}
      <dialog ref={confirmRef} aria-labelledby={`${id}-confirm`} onClose={() => setConfirming(null)}>
        <form method="dialog" onSubmit={confirm}>
          <h1 id={`${id}-confirm`}>
            {confirming && `¿${toggle.actions[Number(isOff(confirming))]} ${name(confirming)}?`}
          </h1>
          <label htmlFor={`${id}-confirm-reason`}>Motivo (opcional, queda en el registro)</label>
          <input id={`${id}-confirm-reason`} name="reason" maxLength={500} autoComplete="off" autoFocus />
          <div className="row-actions">
            <button value="cancel" formNoValidate>Cancelar</button>
            <button value="confirm">{confirming && toggle.actions[Number(isOff(confirming))]}</button>
          </div>
        </form>
      </dialog>
    </section>
  )
}
