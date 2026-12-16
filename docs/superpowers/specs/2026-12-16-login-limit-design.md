# Límite de intentos fallidos de inicio de sesión

## Por qué

Que no se pueda probar contraseñas sin fin contra un usuario.

## Enfoques

- **A (elegido): por usuario.** 5 intentos fallidos en 15 minutos bloquean ese nombre de usuario
  15 minutos. Riesgo aceptado: alguien puede dejar fuera a otro a propósito.
- B: por dirección del equipo. En local todo llega desde el proxy de Vite y bloquearía a todos.
- C: por usuario y equipo. Para cuando se publique.

## Diseño

- Se cuentan las filas `auth.login_failed` de `audit_log` con ese `actor` en los últimos 15 minutos
  y posteriores al último `auth.login` correcto de ese usuario (entrar bien pone el contador a cero).
- Con 5 o más, `POST /api/auth/login` responde 429 `too_many_attempts`, «Demasiados intentos
  fallidos. Espera 15 minutos y vuelve a probar.», antes de comprobar la contraseña (aunque sea
  la buena). El intento bloqueado se registra como `auth.login_blocked` y no cuenta como fallido,
  para que el bloqueo no se alargue solo.
- Vale igual para nombres que no existen: la respuesta no revela si el usuario existe.
- Fuentes de datos: `failed_logins_since(username: str, since: datetime) -> int`. `CsvSource` añade
  `occurred_at` a sus filas en memoria.
- La web ya muestra `detail.message`: no cambia.

## Plan

1. Tests (fallan): 5 fallos y luego la contraseña buena → 429; fallos de hace más de 15 minutos no
   cuentan; un login correcto pone el contador a cero; un nombre inexistente se bloquea igual; el
   intento bloqueado se registra como `auth.login_blocked`.
2. Implementar. 3. `pytest`. 4. Prueba real contra Supabase con un usuario de prueba temporal,
   borrado al acabar. 5. Commit.
