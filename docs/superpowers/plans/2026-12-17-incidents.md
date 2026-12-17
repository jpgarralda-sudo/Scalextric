# Incidentes en el mapa (parte A) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Crear, ver, verificar, cerrar y reabrir incidentes desde el mapa, con tipos fijos más «Otro» e identificador visible `INC-0007`.

**Architecture:** Migración 006 sobre `incidents`; métodos nuevos en `CsvSource` y `DbSource` con la misma firma; un router `backend/app/incidents.py` que valida con Pydantic y calcula `code`; en la web, un almacén `data/incidents.ts` como `vehicles.ts`, una capa de marcadores en `JilocaMap` y un panel lateral con lista, ficha y formulario.

**Tech Stack:** FastAPI + Pydantic, psycopg 3 + PostGIS, pytest; React 19 + TypeScript + Leaflet 1.9, oxlint.

**Spec:** `docs/superpowers/specs/2026-12-17-incidents-design.md`

## Global Constraints

- Código, nombres, tablas, comentarios y commits en inglés; todo texto visible en español.
- Rótulo SIMULACIÓN visible (ya lo pone `Layout`; no quitarlo).
- El autor de cada acción es `user["username"]` de `auth.current_user`; nunca viene en el cuerpo.
- Errores con forma `{"detail": {"code": str, "message": str}}` (mensaje en español).
- Cada acción escribe su fila de `audit_log` en la misma transacción (`DbSource`) o en `self.audit` (`CsvSource`).
- Estado de verificación distinguido por color, trazo y texto, nunca solo por color.
- Las coordenadas solo vienen del clic de la persona; nada las genera.
- Valores de `event_type`: `generic`, `fire`, `collapse`, `traffic_accident`, `flood`, `rescue`, `road_closure`, `other`. Etiquetas: Genérico, Incendio, Derrumbe, Accidente de tráfico, Inundación, Rescate, Corte de carretera, Otro.
- `custom_type`: 1–60 caracteres, presente si y solo si `event_type == "other"`. `description`: máx. 500. `reason` y `source`: 1–500.
- `code` = `f"INC-{id:04d}"`.
- Sin dependencias nuevas.
- Commits terminan con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No hacer push sin preguntar.

## Review Focus

1. Doble clic en «Cerrar» o dos personas cerrando a la vez: el segundo recibe 409 `incident_closed`, no un segundo cierre ni un error 500 (`DbSource` bloquea la fila con `FOR UPDATE`). Test en Task 2 (CSV) y comprobación en Task 3 (DB).
2. `custom_type` o `reason` hechos solo de espacios: se rechazan con 422, igual que vacíos. Test en Task 2.
3. Clic en el mapa fuera de la comarca (por ejemplo, en Teruel capital, que tiene base): 422 `outside_area`, y el formulario muestra el mensaje sin perder lo escrito. Test en Task 2.
4. La sesión caduca con la ficha abierta: la acción devuelve 401 y la web vuelve al login (lo hace `apiFetch`); el almacén se vacía con `resetIncidents`. Comprobación en Task 4.
5. Cambiar el interruptor «Ver cerrados» mientras hay una petición en marcha: la lista final corresponde al último estado del interruptor. Comprobación en Task 5.

---

### Task 1: Migración 006 y aplicarla en Supabase

**Files:**
- Create: `backend/migrations/006_incident_types_and_closing.sql`

**Interfaces:**
- Produces: columnas `incidents.event_type` (not null, 8 valores), `custom_type`, `origin`, `created_by`, `closed_at`, `closed_by`, `closure_reason`.

- [ ] **Step 1: Escribir la migración** en el estilo de `005_retired.sql` (comentario de cabecera, `begin; … commit;`):
  - quitar el `CHECK` que puso la 003 sobre `event_type` (su nombre por defecto es `incidents_event_type_check`) y crear uno nuevo con los 8 valores; `alter column event_type set not null`.
  - `add column custom_type text`, con `CHECK ((event_type = 'other') = (coalesce(trim(custom_type), '') <> ''))` y `CHECK (char_length(custom_type) <= 60)`.
  - `add column origin text not null default 'manual' check (origin in ('manual', 'ai'))`, `add column created_by text`.
  - `add column closed_at timestamptz, closed_by text, closure_reason text`, con `CHECK (num_nulls(closed_at, closed_by, closure_reason) in (0, 3))`.

- [ ] **Step 2: Comprobar que la tabla sigue vacía y aplicar** (PowerShell, desde `backend/`, con `.venv` activado). Un script de una vez que lea `DATABASE_URL` con `dotenv` sin imprimirlo, ejecute `select count(*) from incidents` (debe ser 0; si no, parar y avisar) y después el contenido del `.sql`:

```powershell
python -c "import os,psycopg;from dotenv import load_dotenv;load_dotenv('../.env',encoding='utf-8-sig');c=psycopg.connect(os.environ['DATABASE_URL'],prepare_threshold=None);n=c.execute('select count(*) from incidents').fetchone()[0];assert n==0,n;c.execute(open('migrations/006_incident_types_and_closing.sql',encoding='utf-8').read());c.commit();print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Verificar las columnas**

Run: el mismo patrón con `select column_name from information_schema.columns where table_name='incidents' order by 1`.
Expected: aparecen `closed_at`, `closed_by`, `closure_reason`, `created_by`, `custom_type`, `origin`.

- [ ] **Step 4: Commit** — `feat(db): incident types, origin and closing (migration 006)`.

---

### Task 2: API de incidentes con `CsvSource`

**Files:**
- Create: `backend/app/incidents.py`
- Modify: `backend/app/data_source.py` (clase `CsvSource`: `self._incidents: dict[int, dict] = {}` en `__init__` y los métodos de abajo)
- Modify: `backend/app/main.py` (incluir el router con `dependencies=[Depends(auth.current_user)]`)
- Modify: `docs/api-contract.md` (sección 4: sustituir `POST/GET /api/incidents` y `verification` por las rutas del spec, más `close` y `reopen`; quitar el punto «el inicio de sesión se deja para más adelante» de «Por decidir»)
- Test: `backend/tests/test_incidents.py`

**Interfaces:**
- Produces (mismas firmas en `CsvSource` y, en Task 3, `DbSource`; devuelven el dict de la fila o `None` si no existe el id):
  - `list_incidents(include_closed: bool = False) -> list[dict]` — más recientes primero.
  - `create_incident(fields: dict, actor: str) -> dict` — `fields` con `event_type, custom_type, municipality, description, lat, lon`. Pone `origin="manual"`, `created_by=actor`, `verification_status="unverified"`. Log `incident.created`.
  - `verify_incident(incident_id: int, status: str, source: str | None, actor: str, reason: str | None) -> dict | None` — `Conflict("incident_closed")`, `Conflict("same_status")`. `confirmed`: guarda `verification_source=source`, `verified_by=actor`, `verified_at=now`; `dismissed`: `verification_source=None`, `verified_by=actor`, `verified_at=now`; `unverified`: los tres a `None`. Log `incident.verified` con `details={"from", "to", "source"}`.
  - `close_incident(incident_id: int, actor: str, reason: str) -> dict | None` — `Conflict("incident_closed")`. Log `incident.closed`.
  - `reopen_incident(incident_id: int, actor: str, reason: str) -> dict | None` — `Conflict("incident_open")`. Vacía los tres campos de cierre. Log `incident.reopened`.
  - Claves del dict: `id, event_type, custom_type, municipality, description, lat, lon, origin, created_by, created_at, verification_status, verification_source, verified_by, verified_at, closed_at, closed_by, closure_reason`.
- Produces (HTTP): modelo `Incident` con las claves anteriores más `code` (Pydantic `computed_field`, `f"INC-{id:04d}"`); rutas `GET /api/incidents?include_closed=`, `POST /api/incidents` (201), `POST /api/incidents/{id}/verification`, `/close`, `/reopen`.

- [ ] **Step 1: Escribir los tests.** Fixture como en `test_vehicles.py`, con `municipalities.csv` de dos filas en `tmp_path` (`44050,Calamocha,40.9139,-1.2952` y `44036,Báguena,41.0408,-1.3586`, columnas `ine_code,name,lat,lon`) además de `bases.csv`, `vehicles.csv` y `personnel.csv` mínimos. Reutilizar `assert_error` copiándolo. Tests y asserts:
  - `test_create_returns_code_and_starts_unverified`: POST `{"event_type":"fire","municipality":"Calamocha","lat":40.91,"lon":-1.29}` → 201; `code == "INC-0001"`, `verification_status == "unverified"`, `origin == "manual"`, `created_by == "SIM-T01"`, `closed_at is None`.
  - `test_create_other_needs_custom_type`: `other` sin `custom_type` → 422; con `"   "` → 422; con `"Fuga de gas"` → 201 y `custom_type == "Fuga de gas"`.
  - `test_custom_type_only_with_other`: `fire` con `custom_type` → 422.
  - `test_unknown_event_type_rejected`: `"volcano"` → 422.
  - `test_unknown_municipality`: `"Madrid"` → `assert_error(…, 422, "unknown_municipality")`.
  - `test_point_outside_area`: `lat=40.34, lon=-1.10` (Teruel) → `assert_error(…, 422, "outside_area")`.
  - `test_confirm_needs_source`: verification `{"status":"confirmed"}` → 422; con `"source":"Agente en el lugar"` → 200, `verification_source` y `verified_by == "SIM-T01"`.
  - `test_dismiss_and_back_need_reason`: `dismissed` sin `reason` → 422; con reason → 200 y `verification_source is None`; `unverified` con reason → 200 y `verified_by is None`.
  - `test_same_status_conflict`: `unverified` sobre uno nuevo → `assert_error(…, 409, "same_status")`.
  - `test_close_and_reopen`: close sin reason → 422; con `"   "` → 422; con `"Extinguido"` → 200, `closed_by == "SIM-T01"`, `closure_reason == "Extinguido"`; segundo close → 409 `incident_closed`; verification sobre cerrado → 409 `incident_closed`; reopen → 200 y los tres campos `None`; segundo reopen → 409 `incident_open`.
  - `test_list_hides_closed_by_default`: crear dos, cerrar uno; `GET /api/incidents` → solo el abierto; `?include_closed=true` → los dos, el más reciente primero.
  - `test_missing_incident_is_404`: close de `999` → 404.
  - `test_code_grows_past_four_digits`: unit test del modelo, `Incident(id=12345, …).code == "INC-12345"`.
  - `test_every_action_is_audited`: tras crear, confirmar, cerrar y reabrir, las acciones de `source.audit` para `entity_type == "incident"` son `["incident.created", "incident.verified", "incident.closed", "incident.reopened"]`, todas con `actor == "SIM-T01"`, y la de cierre con `reason == "Extinguido"`.
  - `test_requires_session`: `TestClient(app)` sin login → `GET /api/incidents` 401.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `pytest tests/test_incidents.py -v` (desde `backend/`)
Expected: FAIL (404 en las rutas o import error).

- [ ] **Step 3: Implementar `backend/app/incidents.py`** siguiendo `vehicles.py`:
  - `EventType = Literal[…8 valores…]`, `Verification = Literal["unverified", "confirmed", "dismissed"]`.
  - Texto acotado: `Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=N)]`, así los espacios solos dan 422.
  - `NewIncident` (`extra="forbid"`): `event_type`, `custom_type` (60) opcional, `municipality` (100), `description` (500) opcional, `lat`, `lon` (float). `model_validator(mode="after")`: `custom_type` presente si y solo si `event_type == "other"`.
  - `VerificationChange`: `status`, `source` (500) opcional, `reason` (500) opcional; validador: `confirmed` exige `source`; los otros dos exigen `reason`.
  - `ReasonBody`: `reason` (500) obligatorio.
  - `CONFLICTS = {"incident_closed": "El incidente está cerrado.", "incident_open": "El incidente no está cerrado.", "same_status": "El incidente ya tiene ese estado."}`.
  - En el POST: municipio por `name` en `source.list_municipalities()` (422 `unknown_municipality`, mensaje `f"No existe el municipio {name}."`); zona de trabajo = caja de lat/lon de esos municipios ampliada 0,1° por cada lado (422 `outside_area`, «El punto está fuera de la comarca del Jiloca.»).
  - `None` del almacén → 404 `incident_not_found` («No existe el incidente.»).

- [ ] **Step 4: Implementar los métodos en `CsvSource`.** Ids consecutivos desde 1; `created_at`/`verified_at`/`closed_at` con `datetime.now(timezone.utc)`; devolver copias (`dict(item)`); `self.log(...)` para cada acción.

- [ ] **Step 5: Ejecutar todos los tests**

Run: `pytest -v`
Expected: todo PASS (los anteriores también).

- [ ] **Step 6: Actualizar `docs/api-contract.md`** como dice «Files».

- [ ] **Step 7: Commit** — `feat(api): create, verify, close and reopen incidents (CSV source)`.

---

### Task 3: Incidentes en `DbSource`

**Files:**
- Modify: `backend/app/data_source.py` (clase `DbSource`, constante `_INCIDENT_SELECT`)

**Interfaces:**
- Consumes: las firmas de Task 2 (idénticas).
- Produces: el mismo dict; `lat`/`lon` salen de `estimated_zone` con `st_y/st_x` (patrón `_LAT_LON`, sobre `estimated_zone`), `null` si está vacío.

- [ ] **Step 1: Implementar** los cinco métodos. `create_incident` inserta `estimated_zone` con `_POINT`. `verify/close/reopen`: `SELECT … FROM incidents WHERE id = %s FOR UPDATE` dentro de la conexión, comprobar el estado, `UPDATE`, `self._log(conn, …)` y devolver la fila con `_INCIDENT_SELECT`, todo en la misma transacción. Los `Conflict` y los textos de `details` iguales que en `CsvSource`.

- [ ] **Step 2: Comprobar contra Supabase** (PowerShell, desde `backend/`): un script de una vez que use `get_source()` con `DATA_SOURCE=db` (`$env:DATA_SOURCE='db'`) y llame a `create_incident` (tipo `other`, `custom_type="Prueba de desarrollo"`, Calamocha, `40.91, -1.29`, actor `"dev-check"`), `verify_incident(…"confirmed", "Comprobación de desarrollo"…)`, `close_incident`, un segundo `close_incident` (debe lanzar `Conflict("incident_closed")`), `reopen_incident` y `close_incident` de nuevo con motivo «Prueba de desarrollo terminada».
Expected: imprime el `id`, los estados esperados en cada paso y el `Conflict`; el incidente queda cerrado. Contar 5 filas de `audit_log` con `entity_type='incident'` y ese `entity_id`.

- [ ] **Step 3: Ejecutar `pytest -v`** — Expected: todo PASS.

- [ ] **Step 4: Commit** — `feat(db): incidents in the database source`.

---

### Task 4: Tipos y almacén de incidentes en la web

**Files:**
- Create: `frontend/src/types/incidents.ts`
- Create: `frontend/src/data/incidents.ts`
- Modify: `frontend/src/data/session.ts` (llamar a `loadIncidents()` junto a `loadVehicles()` y a `resetIncidents()` junto a `resetVehicles()`)

**Interfaces:**
- Produces (`types/incidents.ts`): `type EventType` (8 valores), `type Verification`, `type Incident` (claves del dict de Task 2 más `code: string`; `lat`/`lon` `number | null`; fechas `string`), `EVENT_TYPE_LABELS: Record<EventType, string>`, `VERIFICATION_LABELS: Record<Verification, string>` = Sin comprobar / Confirmado / Descartado, `incidentTitle(incident: Incident): string` (etiqueta del tipo, o `custom_type` si es `other`).
- Produces (`data/incidents.ts`), siguiendo `vehicles.ts` (`useSyncExternalStore`, `apiFetch`, `errorMessage`, `OFFLINE`):
  - `loadIncidents(includeClosed?: boolean): Promise<void>` — recuerda `includeClosed`; ignora respuestas de una petición anterior (contador de petición) para cumplir el punto 5 de Review Focus.
  - `resetIncidents(): void`
  - `createIncident(input: NewIncident): Promise<Incident | null>` — `NewIncident = { event_type, custom_type?, municipality, description?, lat, lon }`.
  - `verifyIncident(id: number, status: Verification, text: string): Promise<boolean>` — `text` va como `source` si `status === 'confirmed'`, si no como `reason`.
  - `closeIncident(id: number, reason: string): Promise<boolean>`, `reopenIncident(id: number, reason: string): Promise<boolean>`.
  - Tras cada acción correcta, `loadIncidents()` con el último `includeClosed`.
  - `useIncidents(): Incident[]`, `useIncidentsError(): string | null`, `useShowClosed(): boolean`.

- [ ] **Step 1: Implementar los dos ficheros y el cambio en `session.ts`.**
- [ ] **Step 2: Comprobar tipos y estilo**

Run: `npm run build` y `npm run lint` (desde `frontend/`)
Expected: sin errores.

- [ ] **Step 3: Commit** — `feat(web): incident types and store`.

---

### Task 5: Marcadores, lista y ficha

**Files:**
- Modify: `frontend/src/components/JilocaMap.tsx`
- Modify: `frontend/src/components/Icon.tsx` (exportar `SHAPES`; añadir formas `generic`, `collapse`, `traffic_accident`, `flood`, `rescue`, `other`; `fire` y `road` ya existen)
- Create: `frontend/src/components/IncidentPanel.tsx` (lista, interruptor «Ver cerrados», botón «Nuevo incidente», ficha)
- Modify: `frontend/src/pages/MapPage.tsx` (quitar la sección «Focos» de `SECTIONS`; colocar mapa y panel; ajustar el texto `map-summary`)
- Modify: `frontend/src/App.css` (estilos del panel y de los marcadores)

**Interfaces:**
- Consumes: Task 4.
- Produces: `JilocaMap` acepta `{ incidents: Incident[]; selectedId: number | null; onSelect(id: number): void; placing: boolean; onPlace(lat: number, lon: number): void }`. `MapPage` guarda `selectedId` y `placing`.
- `EVENT_ICON: Record<EventType, IconName>` en `IncidentPanel.tsx` (exportado; Task 6 y el mapa lo usan).

- [ ] **Step 1: Separar el mapa de sus capas.** El mapa se crea una vez (ref `mapRef`); municipios y bases siguen en su efecto; los incidentes van en un `L.layerGroup` propio que se vacía y redibuja cuando cambian `incidents` o `selectedId`, sin recrear el mapa. Cada incidente con `lat`/`lon` es un `L.marker` con `L.divIcon` (svg del `SHAPES` de su tipo) y tooltip `«INC-0007 · Incendio · Sin comprobar»`; clic → `onSelect`. Clases CSS por estado: `unverified` borde discontinuo, `confirmed` borde continuo, `dismissed` opacidad reducida, cerrado en gris; el seleccionado, más grande.

- [ ] **Step 2: Panel.** Lista de `useIncidents()`: código, `incidentTitle`, municipio y estado en texto (y «Cerrado» si `closed_at`); descartados tachados. Interruptor «Ver cerrados»: un `<input type="checkbox">` nativo con su `<label>` (no hay componente de interruptor en el proyecto) que llama a `loadIncidents(valor)`. Mensaje de `useIncidentsError()` con `role="alert"`. Lista vacía: «No hay incidentes abiertos.».

- [ ] **Step 3: Ficha del seleccionado.** Código, tipo, municipio, descripción, estado, «Creado por X, hh:mm», y si está cerrado «Cerrado por X: motivo». Botones solo para los estados a los que puede pasar (Confirmar / Descartar / Volver a sin comprobar) y «Cerrar incidente» o «Reabrir». Cada botón abre un `<dialog>` con `method="dialog"` como el de `ResourceAdmin.tsx`, con un campo obligatorio (`required`, `maxLength={500}`): «Fuente» para confirmar, «Motivo» para lo demás. Al aceptar llama a la función de Task 4; si devuelve `false`, el diálogo muestra el error y no se cierra.

- [ ] **Step 4: `npm run build` y `npm run lint`** — Expected: sin errores.

- [ ] **Step 5: Comprobación en el navegador (modo CSV)**: backend y `npm run dev` en marcha; con «Ver cerrados» apagado, pulsarlo dos veces seguidas rápido y comprobar que la lista coincide con el estado final del interruptor (Review Focus 5). Borrar la cookie de sesión con la ficha abierta, pulsar «Cerrar incidente» y comprobar que vuelve al login (Review Focus 4).

- [ ] **Step 6: Commit** — `feat(web): incidents on the map with list and detail`.

---

### Task 6: Crear un incidente desde el mapa

**Files:**
- Create: `frontend/src/components/IncidentForm.tsx`
- Modify: `frontend/src/components/JilocaMap.tsx` (modo `placing`)
- Modify: `frontend/src/pages/MapPage.tsx`

**Interfaces:**
- Consumes: `createIncident`, `EVENT_TYPE_LABELS`, `useReference().municipalities`, props `placing`/`onPlace` de Task 5.
- Produces: `IncidentForm` con props `{ point: { lat: number; lon: number }; onDone(created: Incident | null): void }`.

- [ ] **Step 1: Modo colocar.** «Nuevo incidente» pone `placing = true`: cursor de cruz en el mapa (clase CSS en el contenedor), aviso «Pulsa en el mapa donde está el incidente» con botón «Cancelar»; Esc también cancela. Clic en el mapa → `onPlace(lat, lon)` y sale del modo.

- [ ] **Step 2: Formulario** en `<dialog>`: tipo (`<select>` con las 8 etiquetas, por defecto Genérico); si es «Otro», campo «¿Qué tipo?» `required maxLength={60}`; municipio (`<select>` con los municipios, preseleccionado el más cercano al punto por distancia euclídea en grados, suficiente a esta escala); descripción (`<textarea maxLength={500}>`, opcional). «Guardar» llama a `createIncident`; si falla (p. ej. `outside_area`), muestra el mensaje y conserva lo escrito (Review Focus 3); si va bien, cierra, selecciona el nuevo incidente y el mapa lo muestra.

- [ ] **Step 3: `npm run build` y `npm run lint`** — Expected: sin errores.

- [ ] **Step 4: Prueba completa en el navegador contra Supabase** (`DATA_SOURCE=db`): crear un incidente «Otro» («Prueba de desarrollo») en Calamocha; confirmarlo con fuente; descartarlo con motivo; cerrarlo; verlo con «Ver cerrados»; reabrirlo; cerrarlo otra vez. Pulsar fuera de la comarca y ver el mensaje. Comprobar que el borde cambia con el estado y que el texto del estado está en la lista. Comprobar en `audit_log` las filas de ese incidente.
Expected: todo como se describe; el incidente de prueba queda cerrado.

- [ ] **Step 5: Commit** — `feat(web): create incidents by clicking on the map`.
