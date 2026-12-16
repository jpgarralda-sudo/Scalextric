# Administración de servicios y recursos

## Por qué

El administrador da de alta, edita y retira los recursos de la plataforma. Retirar no borra: lo
retirado sale de las listas y no se puede usar, pero queda en la base y en el historial.

## Enfoque (aprobado)

Backend con rutas y validaciones propias de cada recurso; en la web, un componente común de lista
y formulario. Orden: 1) bases y vehículos, 2) personal, 3) material, 4) mantenimiento (con la regla
de avería abierta o ITV caducada). Descartado: un CRUD genérico para todas las tablas.

## Común

- Migración `005_retired.sql`: `retired_at timestamptz` en `bases`, `vehicles`, `personnel` y
  `equipment` (vacío = en uso).
- Rutas en `/api/admin/<recurso>`: `GET` (incluye retirados), `POST` (alta), `PATCH /{id}` (edición;
  `"retired": true|false` retira o recupera). Solo administradores.
- `audit_log`: `<recurso>.created`, `.updated` (solo campos cambiados), `.retired`, `.restored`, en la
  misma transacción que el cambio.
- Las rutas de uso diario (`GET /api/bases`, `GET /api/vehicles`) no devuelven lo retirado.
- Tras guardar en administración, la web recarga sus listas de inventario y mapa.

## Parte 1: bases y vehículos

- Base: nombre (único), municipio (opcional; si se indica, debe existir), latitud y longitud
  (números válidos; las escribe la persona, nunca la IA).
- No se puede retirar una base con vehículos en uso (409 `base_has_vehicles`).
- Vehículo: indicativo (único), tipo, dotación mínima (≥ 1), agua (≥ 0 L), combustible (0–100 %),
  base (en uso, obligatoria).
- No se puede retirar un vehículo en camino, en intervención o de regreso (409 `vehicle_busy`).
- Un vehículo retirado no admite cambios de estado (409 `vehicle_retired`).
- Datos repetidos: 409 `name_taken` / `call_sign_taken`.

## Cómo sabremos que funciona

Tests de cada regla con `CsvSource`; prueba real en Edge contra Supabase con una base y un
vehículo de prueba que quedan retirados al acabar.

## Parte 2: personal

- Persona: indicativo (único, ficticio), función, turno, base (en uso, obligatoria) y vehículo
  (opcional; en uso y de la misma base: 422 `unknown_vehicle` / `vehicle_not_in_base`).
- Se puede retirar a cualquiera, también en plena emergencia (decisión del usuario): conserva el
  vehículo en el historial pero deja de contar en la dotación al momento.
- Recuperar exige base y vehículo en uso (409 `base_retired` / `vehicle_retired`).
- No se puede retirar una base con personal en uso (409 `base_has_personnel`).
- El estado de la persona no se edita en administración.
- Pendiente menor: mover de base un vehículo con dotación deja a su personal en la base antigua.

## Parte 3: material

- Material: tipo, unidades en total, mínimo recomendado, ubicación (texto libre, como en el
  esquema) y caducidad o próxima revisión (opcional; se admite una fecha pasada).
- Las unidades disponibles empiezan igual que el total. Cambiar el total mueve los disponibles lo
  mismo; las unidades que están fuera no se tocan. No puede bajar de ellas ni retirarse mientras
  haya alguna fuera (409 `equipment_in_use`).
- `below_minimum` = disponibles por debajo del mínimo. La web marca también la fecha caducada.
- Fuera de esta parte: las entradas y salidas de los operadores (`POST /api/equipment/{id}/movements`
  en el contrato).

## Parte 4: mantenimiento

- Parte: vehículo (en uso; no se cambia después), tipo (revisión o avería), notas, próxima revisión
  e ITV válida hasta. Los partes no se retiran: se cierran y, si fue un error, se reabren
  (`maintenance.closed` / `maintenance.reopened`).
- `blocked_by` en cada vehículo: `breakdown` si tiene una avería abierta, `itv_expired` si la ITV
  del parte más reciente que la tenga es anterior a hoy. Sin ningún dato de ITV no se bloquea.
- Enviar un vehículo bloqueado (pasarlo a «en camino») da 409 `vehicle_blocked`. Sí puede
  volver si ya estaba fuera. La web no lo cuenta como libre y dice por qué.
- Atajo: el «hoy» de la base es el día UTC.

## Pendientes menores (revisión del 16-12-2026)

- Recuperar a una persona no comprueba que su vehículo siga en su base (si el vehículo se movió).
- `CsvSource` usa el día local para la ITV y la base el día UTC.
- La tabla de vehículos de administración no se recarga al cambiar personal o mantenimiento, y no
  muestra el estado ni el bloqueo.
- Las comprobaciones de base y vehículo van fuera de la transacción (dos administradores a la vez).
- Recuperar un vehículo sin base dice «base retirada».
- La API no comprueba la dotación mínima antes de enviar (solo la web).
- Por decidir: motivo en el registro de las acciones de administración y valores de alta en `*.created`.

## Motivo y dotación (decisiones del usuario, 16-12-2026)

- Todas las acciones de administración (también las de usuarios) aceptan `reason`, opcional y de
  500 caracteres como mucho; queda en `audit_log.reason`. Retirar, recuperar, cerrar y reabrir
  piden confirmación en un `<dialog>` modal con el motivo.
- La API comprueba la dotación mínima: un vehículo con menos personal en uso que `min_crew` no
  puede salir de la base (409 `crew_incomplete`). Como los bloqueos, solo al salir desde
  «disponible» o «fuera de servicio».
