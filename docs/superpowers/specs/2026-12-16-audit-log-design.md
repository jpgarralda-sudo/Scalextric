# Registro de acciones en audit_log

## Por qué

Saber quién hizo cada cambio y cuándo (regla del proyecto). El motivo es opcional.

## Qué se registra

| Acción (`action`) | `entity_type` / `entity_id` | `actor` | `details` |
|---|---|---|---|
| `vehicle.status_changed` | `vehicle` / id | usuario de la sesión | `{"from", "to"}` y, en un envío, `"municipality_code"` |
| `auth.login` | `user` / id | usuario | — |
| `auth.logout` | `user` / id | usuario | — |
| `auth.login_failed` | `user` / null | nombre de usuario escrito | — |

`reason` se guarda cuando llega (PATCH de vehículos); si no, queda vacío. `occurred_at` lo pone la base.

## Enfoques

- **A (elegido):** el backend escribe el registro en la misma transacción que el cambio: nunca hay
  cambio sin registro ni registro sin cambio. Consulta desde Supabase.
- B: A más pantalla de consulta. Se deja para la gestión de usuarios (zona de administración).
- C: disparadores en la base. Descartado: la base no conoce al usuario de la sesión.

## Diseño

- `PATCH /api/vehicles/{id}` acepta `municipality_code` opcional (debe existir en municipios; si
  no, 422 `unknown_municipality`). La web lo envía en «Enviar a emergencia».
- Fuentes de datos: `set_vehicle_status(vehicle_id, status, actor, reason=None,
  municipality_code=None)` escribe estado y registro juntos (`DbSource`: una transacción, lee el
  estado anterior con `FOR UPDATE`). `log(actor, action, entity_type, entity_id=None)` para los
  eventos de sesión. `CsvSource` guarda el registro en memoria (`audit` lista) para los tests.
- Login correcto, fallido y logout llaman a `log`.

## Plan

1. Tests (fallan): registro del cambio de estado con autor de la sesión, from/to y motivo; envío con
   municipio; municipio desconocido → 422 y sin cambio ni registro; login, login fallido y logout
   registrados; sin sesión no se registra nada.
2. Implementar fuentes, rutas y la web (`sendVehicle` manda `municipality_code`).
3. `pytest`, `npm run build`, `npm run lint`.
4. Prueba real contra Supabase: cambiar un estado y un login, leer las filas de `audit_log`,
   y devolver el vehículo a su estado.
5. Commit.
