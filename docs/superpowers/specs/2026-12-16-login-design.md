# Inicio de sesión: usuarios, sesiones y pantalla de acceso

## Por qué

La web y la API están abiertas a cualquiera. El equipo quiere que solo entren usuarios dados de
alta, con contraseñas guardadas de forma segura, y que el backend dé o deniegue el acceso en cada
petición. Además, cada cambio debe llevar como autor a la persona que lo hace (regla del proyecto:
hora, autor y motivo), en lugar del operador fijo `OP-01`.

## Objetivos

1. Un usuario administrador y varios de prueba en la tabla `users` (migración 002), todos ficticios.
2. Contraseñas guardadas solo como hash lento con sal; nunca en claro, ni en el repositorio ni en logs.
3. Inicio y cierre de sesión con sesiones guardadas en la base de datos (cierre y desactivación cortan
   el acceso al momento).
4. Toda ruta `/api/*` exige sesión válida, salvo el propio inicio de sesión. `/health` sigue pública.
5. Pantalla de inicio de sesión en la web; sin sesión no se ve ninguna otra pantalla.
6. El autor de los cambios de estado de vehículos es el usuario de la sesión.

## Fuera de alcance

- Gestión de usuarios desde la web (alta, baja, cambio de contraseña). `is_admin` se guarda pero no
  da permisos extra todavía.
- Recuperar contraseña, registro abierto, inicio de sesión con terceros.
- Límite de intentos fallidos (anotado como riesgo: es una simulación sin exposición pública).
- Escribir en `audit_log` (sigue siendo T18).

## Lo que haría que fallase aunque funcione

- Una contraseña en claro en el repositorio, en un log o en la respuesta de la API.
- Un mensaje de error que deje distinguir «usuario no existe» de «contraseña incorrecta».
- Una pantalla sin el rótulo SIMULACIÓN (también la de inicio de sesión).
- Datos de usuario que parezcan de una persona real.

## Restricciones

- Sin dependencias nuevas: `hashlib.scrypt`, `secrets`, `hmac` de la librería estándar de Python.
- Supabase: tablas nuevas con row level security activado y sin políticas, como las demás.
- Código y nombres en inglés; textos visibles en español.
- El correo debe cumplir el CHECK de `users` (dominios reservados: `example.com`, `.test`, ...).

## Enfoques considerados

- **A. Sesiones en base de datos (elegido).** Código aleatorio en cookie HttpOnly; en la tabla se
  guarda solo su hash. Cierre y desactivación cortan el acceso al instante. Cuesta una tabla.
- B. Ficha firmada en la cookie con clave en `.env`. Sin tabla, pero el cierre de sesión no invalida
  una cookie copiada hasta que caduca.
- C. JWT con librería. Igual que B y añade una dependencia.

## Diseño

### Base de datos

Migración `backend/migrations/004_sessions.sql`, tabla `sessions`:

- `token_hash text primary key` — SHA-256 en hexadecimal del código de la cookie (si se filtra la
  tabla, no sirve para entrar).
- `user_id bigint not null references users (id) on delete cascade`
- `created_at timestamptz not null default now()`
- `expires_at timestamptz not null`
- RLS activado, sin políticas.

Se aplica a la base de datos actual una vez (y `load_db.py` la aplica en bases nuevas, ya que
recorre todas las migraciones).

### Contraseñas

- Formato guardado en `password_hash`: `scrypt$16384$8$1$<sal base64>$<hash base64>`
  (`n=2**14, r=8, p=1`, sal de 16 bytes, hash de 32 bytes).
- Verificación con `hmac.compare_digest`. Si el usuario no existe o está inactivo se calcula igual un
  scrypt sobre un hash ficticio, para que el tiempo de respuesta no lo delate.

### Usuarios iniciales

Script `backend/create_users.py` (desde `backend/`, usa `DATABASE_URL`):

- Crea, si no existen por `username`: `admin` (administrador), `SIM-OP01`, `SIM-OP02`, `SIM-OP03`
  (operadores) y `SIM-OP09` (inactivo, para probar la denegación). Nombres ficticios, correos
  `<username en minúsculas>@example.com`.
- Genera para cada usuario creado una contraseña aleatoria (`secrets.token_urlsafe(12)`) y la
  muestra una sola vez en la terminal. No la escribe en ningún fichero. Los usuarios que ya
  existen no se tocan.
- Las variables de entorno `SEED_ADMIN_PASSWORD` y `SEED_USER_PASSWORD`, si existen, sustituyen a
  las contraseñas aleatorias (del administrador y del resto). Nunca se escriben en el repositorio.
- **Decisión del usuario:** quien construye aplica la migración 004 y crea los usuarios con
  `admin` / `root` y el resto `1234`. Son contraseñas débiles, aceptadas para la demo en local;
  deben cambiarse antes de publicar la web.

### Despliegue

Se asume un solo origen (web y API en la misma dirección), como hoy con el proxy de Vite. Si se
despliegan en dominios distintos (Vercel y Render), habrá que revisar `SameSite`, CORS con
credenciales y la protección contra CSRF (peticiones lanzadas desde otra web con tu sesión).
Anotado como riesgo, no se construye ahora.

### API

Prefijo `/api/auth`. Errores con la forma común `{ "detail": { "code", "message" } }`.

- `POST /api/auth/login` — cuerpo `{ "username", "password" }`. Correcto: crea sesión de 8 horas
  (un turno), responde 200 con el usuario y pone la cookie `session` (`HttpOnly`, `SameSite=Strict`,
  `Path=/`, `Max-Age` 8 h; `Secure` cuando la petición llega por HTTPS). De paso borra las sesiones
  caducadas. Incorrecto o inactivo: 401 `invalid_credentials`, «Usuario o contraseña incorrectos.».
- `POST /api/auth/logout` — borra la sesión de la tabla y la cookie. 204. Sin sesión, también 204.
- `GET /api/auth/me` — 200 con el usuario de la sesión.
- Usuario devuelto: `{ "id", "username", "first_name", "last_name", "is_admin" }` (nunca el hash).

Dependencia `current_user` en todas las rutas `/api/*` salvo `login` y `logout`: sin cookie,
cookie desconocida, sesión caducada o usuario inactivo → 401 `not_authenticated`, «Inicia sesión
para continuar.».

`PATCH /api/vehicles/{id}`: el autor pasa a ser `current_user.username`; el campo `actor` del
cuerpo deja de existir (el cuerpo solo lleva `status` y `reason`).

### Dónde viven usuarios y sesiones

Los métodos de usuarios y sesiones se añaden a las dos fuentes de datos (`DbSource` y
`CsvSource`). `CsvSource` los guarda en memoria y empieza sin usuarios: sirve para los tests, que
dan de alta usuarios en memoria. En uso real, iniciar sesión requiere `DATA_SOURCE=db`.

### Web

- Ruta `/login` con su pantalla, fuera de la navegación pero con el rótulo SIMULACIÓN.
- Formulario: usuario y contraseña con sus etiquetas, `autocomplete="username"` y
  `"current-password"`, botón «Entrar» desactivado mientras se envía, error en `role="alert"`.
- Al abrir la web se pide `GET /api/auth/me`. Sin sesión → `/login`. Tras entrar → la pantalla que
  se quería ver (o `/inventory`).
- Cualquier respuesta 401 de la API devuelve a `/login`.
- En la cabecera: nombre del usuario y botón «Cerrar sesión».
- Los datos (vehículos, bases, municipios) se cargan después de iniciar sesión, no al cargar el
  módulo.

### Documentación

- `CLAUDE.md`: comando `python create_users.py`.
- `docs/api-contract.md` tiene cambios sin guardar del equipo: no se toca; se avisa de que hay que
  añadir las rutas de `/api/auth` y quitar `actor` del PATCH.

## Cómo sabremos que funciona

1. Tests del backend: hash y verificación; login correcto e incorrecto con el mismo mensaje;
   usuario inactivo rechazado; ruta protegida sin cookie → 401; con cookie → 200; logout invalida la
   cookie; sesión caducada → 401; el PATCH firma con el usuario de la sesión.
2. En la base de datos: `password_hash` empieza por `scrypt$` y no contiene la contraseña.
3. En el navegador: sin sesión se ve la pantalla de acceso; con una contraseña mala sale el error;
   con la buena se entra; recargar mantiene la sesión; «Cerrar sesión» vuelve a la pantalla de acceso
   y la API deja de responder con datos.

## Lo que queda a criterio de quien lo construya

Nombres internos, estilos de la pantalla (siguiendo los de la web), estructura de los tests.

## Riesgos anotados tras la revisión

- Al desplegar detrás de un proxy HTTPS (Render, Railway), uvicorn ve `http` y la cookie saldría sin
  `Secure`. Antes de publicar: arrancar con `--proxy-headers --forwarded-allow-ips` adecuados o
  forzar `Secure` por configuración.
- `docs/api-contract.md` debe documentar `/api/auth/*`, el 401 `not_authenticated` y que el PATCH de
  vehículos ya no lleva `actor`.
