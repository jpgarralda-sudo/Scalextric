# Administración: usuarios y registro

## Por qué

El administrador crea y gestiona usuarios y puede consultar quién hizo qué. (Primera parte; la
gestión de servicios y recursos —bases, vehículos, personal, material, mantenimiento— va después.)

## Diseño aprobado

- Pestaña «Administración» solo para administradores; el backend exige `is_admin` en
  `/api/admin/*` (403 `forbidden`, «No tienes permiso para esta acción.»).
- Usuarios: lista; alta (usuario, nombre, apellido, correo, administrador, activo, contraseña);
  edición de nombre, apellido, correo, administrador y activo (el nombre de usuario no cambia: el
  registro lo usa como autor); cambio de contraseña, que cierra todas las sesiones de ese usuario.
- No se borran usuarios: se desactivan.
- Un administrador no puede desactivarse ni quitarse la marca a sí mismo (409 `cannot_change_self`).
- Contraseñas nuevas: 8 a 256 caracteres (422 `invalid_request`).
- Correo con dominio reservado, mismo patrón que el CHECK de `users` (422 `invalid_email`).
  Usuario o correo repetidos: 409 `username_taken` / `email_taken`.
- `audit_log`: `user.created`, `user.updated` (detalles: campos cambiados con su valor nuevo),
  `user.password_changed` (sin detalles). Cada uno en la misma transacción que el cambio.
- Registro: `GET /api/admin/audit?actor=` devuelve las 200 acciones más recientes; la pantalla
  filtra por usuario.

## Enfoques descartados

Una pantalla por usuario (sobra para pocos usuarios) y paginación completa del registro (200 filas
y el filtro bastan en la simulación).

## Plan

1. Backend (TDD): `require_admin`; `app/admin.py` con `GET/POST /api/admin/users`,
   `PATCH /api/admin/users/{id}`, `PUT /api/admin/users/{id}/password`, `GET /api/admin/audit`;
   métodos `list_users`, `create_user`, `update_user`, `set_password`, `list_audit` en las dos
   fuentes. Commit.
2. Web: pestaña y ruta `/admin` (solo administradores), lista y formulario de usuarios, cambio de
   contraseña, tabla del registro con filtro. Build, lint y prueba en Edge. Commit.
3. Prueba real contra Supabase con un usuario de prueba nuevo (queda desactivado al acabar).

## Pendientes menores (revisión del 16-12-2026)

- El bloqueo por ráfagas usa candados del propio proceso: con varios workers de uvicorn hay que
  pasar el recuento y la escritura a una transacción con advisory lock.
- Índice `audit_log (actor, action, occurred_at)` y no anotar más de un `login_blocked` por minuto.
- Calcular la ventana del bloqueo con el reloj de la base (`now() - interval '15 minutes'`).
- Dos administradores que se quitan la marca a la vez pueden dejar la plataforma sin ninguno.
- Correo único sin distinguir mayúsculas; `re.ASCII` en la expresión del correo (evita un 500).
- Avisar antes de cambiar la propia contraseña (cierra la sesión actual).
- La pantalla de administración: limpiar errores tras una carga correcta y no pedir datos si no
  es administrador.
- Tests: PATCH con `username`/`password_hash` → 422; probar el SQL de `DbSource` contra una base.
