# Contrato de la API (T06) — BORRADOR

Estado: pendiente de revisión y aceptación por los cuatro.
Se basa en `backend/migrations/001_initial_schema.sql` y en `docs/calls-format.md`.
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
{ "detail": { "code": "vehicle_itv_expired", "message": "El vehículo BRP-2 tiene la ITV caducada." } }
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

### GET /api/bases

```json
[{ "id": 1, "name": "Base Calamocha", "municipality_code": "44050", "lat": 40.913903, "lon": -1.295167 }]
```

Las carreteras se cargan en el mapa desde `data/roads.geojson`; no necesitan ruta.

## 3. Inventario (T14 a T20)

### GET /api/vehicles?status=available

```json
[{ "id": 3, "call_sign": "BRP-1", "type": "Autobomba ligera", "status": "available",
   "base_id": 1, "min_crew": 2, "crew_count": 3, "water_capacity_l": 1500, "fuel_percent": 80,
   "assignable": true, "blocked_reason": null }]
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
[{ "id": 7, "call_sign": "P-07", "role": "Bombero", "shift": "Mañana", "base_id": 1,
   "vehicle_id": 3, "status": "available", "on_duty_since": "2026-12-16T08:00:00+01:00" }]
```

### PATCH /api/personnel/{id}

```json
{ "status": "out_of_service", "actor": "OP-01" }
```

Salida: la persona actualizada.

### PUT /api/personnel/{id}/vehicle

```json
{ "vehicle_id": 3, "actor": "OP-01" }
```

Salida: la persona actualizada. `vehicle_id: null` la desasigna.

### GET /api/equipment

```json
[{ "id": 2, "type": "Manguera 25 mm", "total_quantity": 40, "available_quantity": 12,
   "min_recommended": 15, "below_minimum": true, "location": "Base Calamocha",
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

### GET /api/calls

Salida: lista de llamadas con el formato anterior, de la más reciente a la más antigua.

### PUT /api/calls/{id}/incident

```json
{ "incident_id": 1, "actor": "OP-01", "reason": "Mismo humo, misma zona" }
```

Salida: la llamada actualizada. `incident_id: null` la separa.

### POST /api/incidents

```json
{ "call_ids": [1], "estimated_zone": { "type": "Point", "coordinates": [-1.34, 41.03] }, "actor": "OP-01" }
```

Salida (201). Siempre nace sin comprobar; `estimated_zone` puede ser `null`.

```json
{ "id": 1, "verification_status": "unverified", "verification_source": null,
  "verified_by": null, "verified_at": null,
  "estimated_zone": { "type": "Point", "coordinates": [-1.34, 41.03] },
  "call_ids": [1], "created_at": "2026-12-16T17:04:00+01:00" }
```

### GET /api/incidents

Salida: lista de focos con el formato anterior.

### POST /api/incidents/{id}/verification

```json
{ "status": "confirmed", "source": "Agente en el lugar", "actor": "OP-01" }
```

Salida: el foco actualizado. Sin `source` no se puede confirmar (409).

## 5. Cortes de carretera (T33)

### POST /api/road-closures

```json
{ "description": "Carretera de Báguena cortada por el fuego", "segment": null, "call_id": 2, "actor": "OP-01" }
```

Salida (201): el corte, con `verification_status: "unverified"`.

### GET /api/road-closures

```json
[{ "id": 1, "description": "Carretera de Báguena cortada por el fuego", "segment": null,
   "call_id": 2, "verification_status": "unverified", "verification_source": null,
   "verified_by": null, "verified_at": null }]
```

`segment`, cuando existe, es un GeoJSON `LineString`.

### POST /api/road-closures/{id}/verification

```json
{ "status": "dismissed", "source": "Patrulla en la carretera", "actor": "OP-01" }
```

Salida: el corte actualizado.

## 6. Medios desplegados (T35)

### POST /api/incidents/{id}/assignments

```json
{ "vehicle_id": 3, "actor": "OP-01" }
```

Salida (201). Si hay avería abierta, ITV caducada, dotación incompleta o ya está asignado: 409.

```json
{ "id": 1, "incident_id": 1, "vehicle_id": 3, "assigned_by": "OP-01",
  "assigned_at": "2026-12-16T17:10:00+01:00", "released_at": null }
```

### GET /api/assignments?active=true

Salida: lista de asignaciones con el formato anterior.

### POST /api/assignments/{id}/release

```json
{ "actor": "OP-01" }
```

Salida: la asignación con `released_at`.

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

1. El inicio de sesión se deja para más adelante. Mientras tanto, `actor` lo envía la pantalla.
2. Las entradas y salidas de material solo quedan en `audit_log`; no hay tabla propia.
3. La tabla `gazetteer` del esquema no tiene `aliases` ni `ngbe_id`, que sí están en `gazetteer.csv`.
4. La posición de los vehículos en el mapa se toma de su foco o de su base; no se guarda posición en ruta.
