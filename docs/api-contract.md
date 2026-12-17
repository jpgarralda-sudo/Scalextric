# Contrato de la API (T06) — BORRADOR

Estado: pendiente de revisión y aceptación por los cuatro.
Se basa en `backend/migrations/` (001 y 002), `docs/calls-format.md` y los ficheros de `data/`.
Todos los datos de los ejemplos son ficticios.

## 1. Reglas comunes

- Rutas bajo `/api` (`/health` se queda como está). Datos en JSON.
- Claves en inglés y `snake_case`; textos visibles en español.
- Puntos como `lat` y `lon`. Líneas y zonas como GeoJSON (orden `[lon, lat]`).
- Fechas en ISO 8601 con zona: `2026-12-16T17:02:10+01:00`.
- Toda acción de una persona lleva `actor` (indicativo ficticio, p. ej. `OP-01`) y queda en `audit_log`.
- La IA propone: ninguna ruta usada por la IA confirma focos, envía medios ni publica avisos.

Errores:

```json
{ "detail": { "code": "vehicle_itv_expired", "message": "El vehículo SIM-CA-BFP tiene la ITV caducada." } }
```

| Código HTTP | Cuándo |
| --- | --- |
| 404 | No existe |
| 409 | Lo impide una regla del producto |
| 422 | Datos mal formados |

Valores de estado (los del esquema):
- Vehículos y personal: `available`, `en_route`, `on_scene`, `returning`, `out_of_service`.
- Verificación: `unverified`, `confirmed`, `dismissed`.

## 2. Datos de referencia

### GET /api/municipalities

Entrada: ninguna.

```json
[{ "ine_code": "44050", "name": "Calamocha", "lat": 40.913903, "lon": -1.295167 }]
```

### GET /api/localities

Entrada: ninguna. Pedanías (entidades de población que dependen de un municipio): las filas `locality` del nomenclátor. No incluye los municipios, los parajes ni las ermitas.

```json
[{ "ine_code": "44050000200", "name": "Collados", "municipality": "Calamocha", "lat": 40.990131, "lon": -1.164215 }]
```

`municipality` es el nombre del municipio del que depende.

### GET /api/bases

```json
[{ "id": 2, "name": "Parque de bomberos de Calamocha", "municipality_code": "44050", "lat": 40.913903, "lon": -1.295167 }]
```

`municipality_code` es `null` en las bases de fuera del Jiloca (Parque de bomberos de Teruel).

Las carreteras se cargan en el mapa desde `data/roads.geojson`; no necesitan ruta.

## 3. Inventario (T14 a T20)

### GET /api/vehicles?status=available

```json
[{ "id": 7, "call_sign": "SIM-CA-BUP", "type": "Autobomba urbana pesada", "status": "available",
   "base_id": 2, "min_crew": 4, "crew_count": 3, "water_capacity_l": 3500, "fuel_percent": 100,
   "assignable": false, "blocked_reason": "Dotación incompleta: 3 de 4" }]
```

`assignable` y `blocked_reason` los calcula el servidor (avería abierta, ITV caducada, dotación).

### PATCH /api/vehicles/{id}

Entrada:

```json
{ "status": "out_of_service", "actor": "OP-01", "reason": "Fallo de la bomba" }
```

Salida: el vehículo actualizado, con el formato anterior.

### GET /api/personnel

```json
[{ "id": 7, "call_sign": "SIM-P07", "role": "Bombero", "shift": "A", "base_id": 2,
   "vehicle_id": 7, "status": "available", "on_duty_since": null }]
```

### PATCH /api/personnel/{id}

```json
{ "status": "out_of_service", "actor": "OP-01" }
```

Salida: la persona actualizada.

### PUT /api/personnel/{id}/vehicle

```json
{ "vehicle_id": 7, "actor": "OP-01" }
```

Salida: la persona actualizada. `vehicle_id: null` la desasigna.

### GET /api/equipment

```json
[{ "id": 2, "type": "Manguera 25 mm", "total_quantity": 40, "available_quantity": 12,
   "min_recommended": 15, "below_minimum": true, "location": "Parque de bomberos de Calamocha",
   "check_due_date": "2027-03-01" }]
```

### POST /api/equipment/{id}/movements

Entrada (negativo es salida, positivo es entrada):

```json
{ "quantity": -3, "reason": "Salida a incendio" }
```

Salida: el material actualizado, con `below_minimum` (verdadero si lo disponible es menor que el mínimo).

El autor es el usuario de la sesión. Un movimiento cambia solo `available_quantity`: una entrada es
material que vuelve o se repone, sin superar `total_quantity`. Las compras cambian el total y se
registran en administración. `reason` es opcional y `quantity` no puede ser 0.

| Código | `detail.code` | Cuándo |
| --- | --- | --- |
| 404 | `equipment_not_found` | No existe el material |
| 409 | `insufficient_stock` | La salida pide más de lo disponible |
| 409 | `exceeds_total` | La entrada supera el total |
| 409 | `equipment_retired` | El material está retirado |

### GET /api/vehicles/{id}/maintenance

```json
[{ "id": 5, "vehicle_id": 3, "kind": "breakdown", "opened_at": "2026-12-16T09:00:00+01:00",
   "closed_at": null, "next_check_date": null, "itv_expiry_date": "2027-05-10",
   "notes": "Fuga en la bomba" }]
```

### POST /api/vehicles/{id}/maintenance

```json
{ "kind": "breakdown", "notes": "Fuga en la bomba", "actor": "OP-01" }
```

Salida (201): el parte creado.

### POST /api/maintenance/{id}/close

```json
{ "notes": "Bomba sustituida", "actor": "OP-01" }
```

Salida: el parte con `closed_at`.

## 4. Llamadas y focos (T26, T30, T32)

### POST /api/calls

Entrada (mismos campos que `calls.json`; el simulador envía `id` como `code`):

```json
{ "code": "C01", "time": "17:02:10", "caller_lat": 41.040631, "caller_lon": -1.357882,
  "text": "Veo humo desde Báguena, hacia el monte." }
```

Salida (201):

```json
{ "id": 1, "code": "C01", "received_at": "2026-12-16T17:02:10+01:00",
  "text": "Veo humo desde Báguena, hacia el monte.",
  "caller_lat": 41.040631, "caller_lon": -1.357882,
  "observed_bearing": null, "extraction": null, "incident_id": null, "grouping_reason": null }
```

Implementado (T26). El autor es el usuario de la sesión. 409 `call_code_taken` si el código ya existe.

### GET /api/calls

Salida: las llamadas de las últimas 24 horas (las que se ven en el mapa), de la más reciente a la más
antigua. `?include_history=true` devuelve todas: nada se borra.

### POST /api/admin/calls/seed

Solo administradores. Carga las 20 llamadas de `data/calls.json` de una vez (todas o ninguna),
conservando la separación entre ellas y con la última a la hora actual.

```json
{ "reason": "Prueba del turno de tarde" }
```

Salida (201): `{ "count": 20 }`. Los códigos llevan el día y el minuto de la carga, por ejemplo
`C01-1712-1830`: **el código del guion es siempre lo que va antes del primer `-`** (lo que espera
`app.evaluation`). 409 `seed_already_loaded` si ya se cargaron en ese minuto. En `audit_log`: un
`call.received` por llamada y un `calls.seeded` con `{"count": 20}`.

### POST /api/calls/{id}/group

Implementado (diseño en `docs/superpowers/specs/2026-12-17-call-grouping-design.md`). Cualquier
usuario con sesión. Sin cuerpo. La IA extrae los datos de la llamada (se guardan en `extraction` y
`observed_bearing`), la une a un incidente abierto o abre uno nuevo (`origin: "ai"`, sin comprobar) y
el código recalcula la posición de ese incidente. Un corte de carretera nunca se une a un fuego.

Salida: la llamada actualizada, con `incident_id` y `grouping_reason`. 404 `call_not_found`;
409 `call_already_grouped`; 502 `ai_failed` si la IA falla o tarda (la llamada queda sin agrupar).
En `audit_log`, con autor `ai` y `requested_by` en `details`: `call.grouped`, `incident.created`,
`incident.relocated` o `call.grouping_failed`.

### PUT /api/calls/{id}/incident

Implementado: agrupación a mano. El autor es el usuario de la sesión; `reason` es opcional.

```json
{ "incident_id": 1, "reason": "Mismo humo, misma zona" }
```

Salida: la llamada actualizada, con `grouping_reason` «Agrupada a mano: <motivo>». `incident_id: null`
la deja sin agrupar. Se recalcula la posición del incidente anterior y del nuevo si son de origen IA
(los creados a mano conservan su punto). 404 `call_not_found` o `incident_not_found`; 409
`incident_closed`. En `audit_log`: `call.regrouped` con `{"from": 3, "to": 1}`.

### Incidentes (implementado; diseño en `docs/superpowers/specs/2026-12-17-incidents-design.md`)

El autor de cada acción es el usuario de la sesión; no se envía `actor`. Crear incidentes a partir
de llamadas: ver `POST /api/calls/{id}/group`.

Formato de un incidente:

```json
{ "id": 7, "code": "INC-0007", "event_type": "other", "custom_type": "Fuga de gas",
  "municipality": "Calamocha", "description": "Olor fuerte junto a la nave", "lat": 40.91, "lon": -1.29,
  "origin": "manual", "created_by": "op01", "created_at": "2026-12-17T10:02:00+01:00",
  "verification_status": "unverified", "verification_source": null, "verified_by": null, "verified_at": null,
  "closed_at": null, "closed_by": null, "closure_reason": null }
```

`event_type`: `generic`, `fire`, `collapse`, `traffic_accident`, `flood`, `rescue`, `road_closure` u
`other` (este último exige `custom_type`, máx. 60). `lat`/`lon` son `null` si no está situado.
`radius_m`: `0` si es un punto exacto, mayor que 0 si es una zona estimada por la IA (centro en
`lat`/`lon`), `null` si no está situado.

### GET /api/incidents

Salida: los incidentes abiertos, del más reciente al más antiguo. `?include_closed=true` incluye los cerrados.

### POST /api/incidents

```json
{ "event_type": "fire", "municipality": "Calamocha", "lat": 40.91, "lon": -1.29, "description": "Humo junto a la carretera" }
```

Salida (201): el incidente, sin comprobar y con `origin: "manual"`. 422 `unknown_municipality` si
el municipio no existe; 422 `outside_area` si el punto queda fuera de la comarca (más unos 10 km).

### POST /api/incidents/{id}/verification

```json
{ "status": "confirmed", "source": "Agente en el lugar" }
```

Confirmar exige `source`; descartar (`dismissed`) o volver a `unverified` exigen `reason` (422 sin
ellos). 409 `incident_closed` si está cerrado; 409 `same_status` si ya tiene ese estado.

### POST /api/incidents/{id}/close y POST /api/incidents/{id}/reopen

```json
{ "reason": "Extinguido" }
```

`reason` obligatorio. 409 `incident_closed` al cerrar uno cerrado; 409 `incident_open` al reabrir uno
abierto. Todo queda en `audit_log`: `incident.created`, `.verified`, `.closed`, `.reopened`.

## 5. Cortes de carretera (T33, implementado)

Cualquier usuario con sesión. El autor de cada acción es el usuario de la sesión; no se envía `actor`.
De momento son independientes de los incidentes `road_closure` que crea la agrupación de llamadas.

### POST /api/road-closures

```json
{ "description": "Carretera de Báguena cortada por el fuego",
  "segment": { "type": "LineString", "coordinates": [[-1.2952, 40.9139], [-1.3586, 41.0408]] },
  "call_id": 2 }
```

`description` obligatoria (máx. 500). `segment` y `call_id` opcionales. `segment` es un GeoJSON
`LineString` con al menos dos puntos en orden `[lon, lat]`, solo números. Salida (201): el corte, con
`verification_status: "unverified"`. 422 `outside_area` si algún punto queda fuera de la comarca
(más unos 10 km): se rechaza el tramo entero; 422 `unknown_call` si la llamada no existe.

### GET /api/road-closures

```json
[{ "id": 1, "description": "Carretera de Báguena cortada por el fuego",
   "segment": { "type": "LineString", "coordinates": [[-1.2952, 40.9139], [-1.3586, 41.0408]] },
   "call_id": 2, "verification_status": "unverified", "verification_source": null,
   "verified_by": null, "verified_at": null, "created_at": "2026-12-17T10:05:00+01:00" }]
```

Del más reciente al más antiguo.

### POST /api/road-closures/{id}/verification

```json
{ "status": "dismissed", "reason": "La patrulla ve la carretera abierta" }
```

Mismas reglas que los incidentes: confirmar exige `source`; descartar (`dismissed`) o volver a
`unverified` exigen `reason` (422 sin ellos). Salida: el corte actualizado. 404 `road_closure_not_found`;
409 `same_status`. En `audit_log`: `road_closure.created` y `road_closure.verified`.

Pendiente: cerrar y reabrir cortes.

## 6. Medios desplegados (T35)

Solo se envían vehículos: la dotación va con ellos. El autor es el usuario de la sesión.

### POST /api/incidents/{id}/assignments

```json
{ "vehicle_id": 3 }
```

Salida (201). El vehículo pasa a `en_route`.

```json
{ "id": 1, "incident_id": 1, "vehicle_id": 3, "personnel_id": null, "assigned_by": "SIM-T01",
  "assigned_at": "2026-12-16T17:10:00+01:00", "released_at": null }
```

404 `incident_not_found` o `vehicle_not_found`. 409 `incident_closed`, `incident_dismissed`, `vehicle_retired`,
`vehicle_assigned`, `vehicle_not_available`, `vehicle_blocked` (avería o ITV) o `crew_incomplete`.

### GET /api/assignments?active=true

Salida: lista de asignaciones con el formato anterior. Sin `active`, incluye las liberadas.

### POST /api/assignments/{id}/release

Sin cuerpo. Salida: la asignación con `released_at`; el vehículo vuelve a `available`.
404 `assignment_not_found`. 409 `already_released`.

### Liberación automática

- Un vehículo que pasa a `available` u `out_of_service` queda liberado.
- Cerrar un incidente libera sus vehículos, que vuelven a `available`.

## 7. Prioridad (T46, T47)

### GET /api/queue

```json
[{ "incident_id": 1, "position": 1, "priority_score": 72, "manual_rank": null,
   "priority_factors": { "wind": 20, "homes": 30, "people_at_risk": 22 },
   "explanation": null }]
```

La puntuación la calcula el código. `explanation` (T48) es la frase de Claude.

### PUT /api/incidents/{id}/rank

```json
{ "manual_rank": 1, "reason": "Hay una residencia cerca", "actor": "OP-01" }
```

Salida: la cola actualizada. Sin `reason`: 422.

## 8. Actualización en vivo (T28)

### GET /api/events (Server-Sent Events)

```
event: call.created
data: {"id": 1}
```

Tipos: `call.created`, `call.updated`, `incident.updated`, `road_closure.updated`,
`assignment.updated`. El evento solo avisa; la pantalla vuelve a pedir el dato.

## 9. Avisos (opcional, T49 a T51)

| Ruta | Entrada | Salida |
| --- | --- | --- |
| `POST /api/incidents/{id}/alerts` | `{"municipality_code": "44033", "actor": "OP-01"}` | Borrador, sin publicar |
| `POST /api/alerts/{id}/approval` | `{"body": "SIMULACIÓN. Texto revisado", "actor": "OP-01"}` | Aviso aprobado y publicado |
| `GET /api/public/alerts?municipality_code=44033` | Ninguna | Solo avisos publicados |

```json
{ "id": 1, "incident_id": 1, "municipality_code": "44033", "body": "SIMULACIÓN. Texto del aviso",
  "approved_by": null, "approved_at": null, "published_at": null }
```

## 10. Por decidir

1. Las rutas ya implementadas toman el autor de la sesión; las que siguen en borrador aún muestran `actor`.
2. Las entradas y salidas de material solo quedan en `audit_log`; no hay tabla propia.
3. La posición de los vehículos en el mapa se toma de su foco o de su base; no se guarda posición en ruta.
