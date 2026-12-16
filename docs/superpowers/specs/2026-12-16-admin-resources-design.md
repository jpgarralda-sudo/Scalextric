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
