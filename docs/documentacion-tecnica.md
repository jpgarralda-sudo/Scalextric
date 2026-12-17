# Scalextric: documentación técnica

> Foto del proyecto el 17 de diciembre de 2026 por la mañana. No recoge los cambios posteriores (focos, datos de inventario, llamadas, extracción).

Describe lo que ya funciona en la web de simulación del centro de emergencias del Jiloca y cómo ejecutarlo.

## Arquitectura

```mermaid
flowchart LR
  W[Web React] -->|/api| S[Servidor FastAPI]
  S --> C[(CSV en data/)]
  S --> D[(Supabase PostgreSQL + PostGIS)]
```

La web llama a rutas `/api`, que Vite reenvía al servidor en el puerto 8001. El navegador nunca habla con la base de datos ni con Claude: las claves se quedan en el servidor, y las reglas se comprueban en un solo sitio.

## Puesta en marcha

Para entrar en la web hace falta `DATA_SOURCE=db`. Con los CSV el servidor arranca, pero no hay ningún usuario y no se puede iniciar sesión.

Hace falta Python, Node y el fichero `.env` en la raíz, copiado de `.env.example`. No se sube nunca al repositorio.

| Variable | Para qué |
| --- | --- |
| `DATABASE_URL` | Cadena de conexión de Supabase |
| `DATA_SOURCE` | `db` para la base de datos; vacío equivale a `csv` |
| `ANTHROPIC_API_KEY` | Clave de Claude; solo la usa el servidor |

### Base de datos, una sola vez

Las migraciones de `backend/migrations` se ejecutan en orden, de `001` a `005`. Después, desde `backend/`, `python create_users.py` crea el administrador y los usuarios de prueba. Las contraseñas salen de `SEED_ADMIN_PASSWORD` y `SEED_USER_PASSWORD`, o se generan y se muestran una sola vez.

El script que carga los datos de partida (`load_db.py`) ya no está en el repositorio: se guarda solo en local.

### Servidor, desde `backend/`

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
uvicorn app.main:app --reload --port 8001
```

### Web, desde `frontend/`

```powershell
npm install
npm run dev
```

La web queda en `http://localhost:5173`. `npm run build` comprueba los tipos y compila, y `npm run lint` revisa el estilo.

## API disponible

Todas las rutas de datos exigen sesión; las de `/api/admin` exigen además ser administrador.

| Ruta | Qué hace | Acceso |
| --- | --- | --- |
| `GET /health` | Indica que el servidor responde | Libre |
| `POST /api/auth/login` | Inicia sesión | Libre |
| `POST /api/auth/logout` | Cierra la sesión | Libre |
| `GET /api/auth/me` | Devuelve el usuario conectado | Sesión |
| `GET /api/municipalities`, `GET /api/bases` | Geografía de referencia | Sesión |
| `GET /api/vehicles` | Lista vehículos; admite `?status=` | Sesión |
| `PATCH /api/vehicles/{id}` | Cambia el estado | Sesión |
| `GET`, `POST /api/admin/users`; `PATCH /api/admin/users/{id}` | Gestiona usuarios | Administrador |
| `PUT /api/admin/users/{id}/password` | Cambia una contraseña | Administrador |
| `GET /api/admin/audit` | Consulta el registro; admite `?actor=` | Administrador |
| `GET`, `POST`, `PATCH /api/admin/bases`, `vehicles`, `personnel`, `equipment` | Alta, edición y retirada | Administrador |
| `GET`, `POST`, `PATCH /api/admin/maintenance` | Partes: abrir, cerrar, reabrir e historial | Administrador |

En las rutas de gestión, `PATCH` lleva el identificador al final. Retirar (`"retired": true`) no borra: el recurso sale de las listas y conserva su historial.

### Cambiar el estado de un vehículo

```json
{ "status": "en_route", "municipality_code": "44050", "reason": "Aviso simulado" }
```

El autor se toma de la sesión, no del cuerpo de la petición. Para sacar un vehículo de la base se comprueba que no esté retirado, que no tenga avería abierta ni ITV caducada y que tenga la dotación mínima.

### Errores

```json
{ "detail": { "code": "vehicle_blocked", "message": "El vehículo tiene una avería abierta o la ITV caducada: no se puede enviar." } }
```

| Código | Cuándo |
| --- | --- |
| 401 | Sin sesión o credenciales incorrectas |
| 403 | Falta permiso de administrador |
| 404 | No existe |
| 409 | Lo impide una regla del producto |
| 422 | Datos mal formados |
| 429 | Cinco intentos fallidos: espera de 15 minutos |

El borrador `docs/api-contract.md` todavía no recoge el inicio de sesión ni las rutas de gestión.

## Base de datos

PostgreSQL con PostGIS en Supabase. Las posiciones se guardan como puntos, líneas o zonas geográficas, lo que permitirá buscar por distancia.

| Grupo | Tablas |
| --- | --- |
| Geografía | `municipalities`, `gazetteer`, `bases` |
| Inventario | `vehicles`, `personnel`, `equipment`, `maintenance_records` |
| Mapa | `calls`, `incidents`, `road_closures`, `assignments`, `public_alerts` |
| Acceso y registro | `users`, `sessions`, `audit_log` |

| Migración | Qué añade |
| --- | --- |
| `001_initial_schema` | Trece tablas y sus reglas |
| `002_users_and_gazetteer` | Usuarios y nombres alternativos de lugares |
| `003_incident_details` | Tipo, municipio y descripción de cada foco |
| `004_sessions` | Sesiones |
| `005_retired` | Fecha de retirada de recursos |

Un fichero ya unido a `main` no se edita: cada cambio va en una migración nueva, para que todas las bases se puedan poner al día en el mismo orden.

### Reglas que garantiza la propia base

- Un foco o un corte no se confirma sin fuente y sin persona que lo confirme.
- Un aviso no se publica sin aprobación.
- Un vehículo o una persona solo tiene una asignación activa.
- Las unidades disponibles de un material no superan el total.
- Los correos de usuario solo admiten dominios reservados, para que no sean reales.

Todas las tablas tienen la protección por filas activada y sin políticas. Así la API web de Supabase no da acceso y solo el servidor, con su conexión directa, lee y escribe.

## Interfaz web

Todas las pantallas muestran el rótulo de SIMULACIÓN, incluida la de acceso.

| Pantalla | Contenido | Estado |
| --- | --- | --- |
| Acceso | Usuario y contraseña | Funciona |
| Inventario | Vehículos: dotación, estado, filtro de libres y envío a un municipio | Funciona |
| Inventario | Personal, material y mantenimiento | Solo el título de cada apartado |
| Mapa | 40 municipios y bases sobre la cartografía del IGN | Funciona |
| Mapa | Llamadas, focos, cortes y medios desplegados | Solo el título de cada apartado |
| Administración | Usuarios, registro, bases, vehículos, personal, material y mantenimiento | Funciona; solo administradores |

El destino de un envío se guarda en el registro, pero la asignación que muestra la pantalla se pierde al recargar.

## Datos de partida y fuentes

La geografía es real; medios, personas, llamadas e incendios son ficticios.

| Fichero en `data/` | Contenido | Origen |
| --- | --- | --- |
| `municipalities.csv` | 40 municipios | IAEST y CartoCiudad |
| `gazetteer.csv` | 1458 lugares | IAEST y Nomenclátor del IGN |
| `roads.geojson` | 51 carreteras | CNIG |
| `bases.csv` | 3 bases, posición aproximada | Fuentes oficiales |
| `vehicles.csv` | 12 vehículos con indicativo `SIM-` | Tipos reales; dotación y casi toda el agua, inventadas |
| `personnel.csv` | 15 personas | Inventado |
| `calls.json`, `calls_answers.json` | 20 llamadas y 3 focos | Inventado |
| `risk_factors.csv`, `wind.json` | Población, riesgo y viento | Población real; el resto simulado |

El detalle de fuentes y licencias está en `data/SOURCES.md`; algunas atribuciones siguen pendientes de confirmar. Los scripts que generaban los datos se han retirado del repositorio. El fichero de respuestas sirve para medir la agrupación y nunca se envía a la IA.

Todavía no hay datos de material ni de mantenimiento.

## Decisiones técnicas y limitaciones

| Decisión | Motivo |
| --- | --- |
| Las reglas de envío se comprueban en el servidor | La pantalla se puede saltar; el servidor no |
| La sesión va en una cookie que el código de la web no puede leer, y en la base solo su huella | Cerrar sesión o desactivar a alguien corta el acceso al momento |
| Contraseñas guardadas con `scrypt` | Es de la biblioteca estándar y no añade dependencias |
| Retirar en lugar de borrar | El historial sigue explicando cada decisión |
| Cada acción se anota en `audit_log` | Permite saber quién hizo qué y cuándo |
| Las pruebas usan datos en memoria | Se ejecutan sin base de datos ni claves |

### Limitaciones conocidas

- El bloqueo por intentos fallidos solo es fiable con un único proceso del servidor.
- La ITV se da por caducada según la fecha de la base de datos, en horario UTC.
- Cada petición abre su propia conexión con la base de datos.
- La conexión con Claude está preparada, pero no se ha probado con una clave real.
