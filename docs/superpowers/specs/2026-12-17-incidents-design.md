# Incidentes en el mapa (parte A)

## Por qué

El centro tiene que ver en el mapa qué está pasando: cada incidente con su tipo, dónde está, si está
comprobado y si sigue abierto. Este es el primero de tres trabajos:

- **A (este documento):** incidentes creados a mano, tipos, identificador visible, verlos en el mapa,
  cerrarlos y reabrirlos.
- **B (después):** enviar efectivos pulsando el incidente en el mapa (usa `assignments` y las
  comprobaciones de avería, ITV y dotación que ya existen).
- **C (después):** un agente de IA crea incidentes a partir de las llamadas. Nacen siempre «sin
  comprobar», marcados como propuestos por IA; solo una persona los confirma, descarta o les envía
  medios. La IA no da coordenadas: el lugar se busca en el nomenclátor o queda sin situar.

A deja preparado lo que B y C necesitan (el campo de origen, incidentes sin situar), sin construirlos.

## Objetivos

- Una persona con sesión iniciada crea un incidente pulsando en el mapa.
- Cada incidente tiene un tipo de una lista fija, o «Otro» con un texto libre.
- Cada incidente muestra un identificador propio, `INC-0007`, igual en el mapa, la lista y el registro.
- Una persona confirma o descarta un incidente indicando la fuente.
- Una persona cierra un incidente resuelto, con motivo, y puede reabrirlo, con motivo.
- Todo cambio queda en `audit_log` con hora, autor y motivo.

## Fuera de A

- Enviar medios (B), crear incidentes desde llamadas o con IA (C), agrupar llamadas.
- Prioridad y cola (`priority_score`, `manual_rank`): se quedan como están.
- Actualización en vivo (SSE): la lista se recarga tras cada acción propia.
- Editar tipo, lugar o descripción después de crear. Si hace falta, se cierra y se crea otro.
  *(Decisión mía, para no abrir otra ruta de edición; se puede añadir luego.)*
- Una tabla de tipos ampliable por el administrador (opción 2, descartada).

## Antipatrones (fracaso aunque funcione)

- Que el estado se distinga solo por color.
- Que un incidente cerrado desaparezca sin rastro: debe poder verse y reabrirse.
- Que la IA o el código inventen coordenadas.

## Enfoque elegido: lista fija más «Otro»

Se consideraron tres formas de guardar el tipo:

1. **Lista fija más «Otro» con texto libre (elegida).** Una restricción `CHECK` con valores conocidos y
   un campo `custom_type` para «Otro». Una sola migración; cada tipo fijo tiene icono; la IA de C solo
   puede elegir valores conocidos.
2. Tabla `incident_types` ampliable desde Administración. Descartada: otro formulario, iconos para
   tipos desconocidos y más código en los dos modos de datos para una necesidad que aún no hay.
3. Texto libre. Descartada: «incendio», «fuego» e «incendio forestal» serían tres tipos distintos.

## Datos

Migración `backend/migrations/006_incident_types_and_closing.sql` (se ejecuta una vez, tras la 005).
La 003 ya está aplicada en Supabase y añadió `event_type`, `municipality` y `description`.
La tabla `incidents` está vacía en Supabase (confirmado por el usuario), así que no hace falta
rellenar filas antiguas. La 006 la aplica Claude con `psycopg` usando `DATABASE_URL` del `.env`
(sin mostrar su valor), dentro de una transacción, antes de la prueba en el navegador.

- `event_type`: se sustituye su `CHECK` por la lista nueva y pasa a `not null`.
  Valores y texto en pantalla:

  | Valor | En pantalla |
  |---|---|
  | `generic` | Genérico |
  | `fire` | Incendio |
  | `collapse` | Derrumbe |
  | `traffic_accident` | Accidente de tráfico |
  | `flood` | Inundación |
  | `rescue` | Rescate |
  | `road_closure` | Corte de carretera |
  | `other` | Otro (se muestra `custom_type`) |

  `road_closure` se mantiene porque `data/calls_answers.json` lo usa y la 003 ya lo admitía. No
  sustituye a la tabla `road_closures` (cortes con tramo), que es otro trabajo.
- `custom_type text`: obligatorio (no vacío, máx. 60 caracteres) si y solo si `event_type = 'other'`
  (`CHECK`).
- `origin text not null default 'manual' check (origin in ('manual', 'ai'))`: en A todo es `manual`;
  C usará `ai`.
- `created_by text`: usuario que lo crea (en C, el usuario que acepta la propuesta o `ai`; lo decide C).
- `closed_at timestamptz`, `closed_by text`, `closure_reason text`: vacíos mientras está abierto.
  `CHECK`: o los tres vacíos o los tres rellenos.
- Sin columna para el identificador visible: se calcula como `INC-` + `id` con 4 cifras
  (`INC-0007`, `INC-12345` si pasa de 9999). Lo calcula el backend y lo devuelve como `code`.
- `estimated_zone` sigue siendo la ubicación. En A siempre es un punto que ha pulsado la persona.
- `municipality` (nombre, referencia a `municipalities`) es obligatorio al crear a mano.

`CsvSource` guarda los incidentes en memoria, como el resto de cambios (se pierden al reiniciar),
y aplica las mismas reglas que la base de datos.

## API

Todas con sesión iniciada (cualquier usuario, no solo administradores). El autor es siempre el
usuario de la sesión; nunca lo envía la pantalla. Errores con el formato común
`{"detail": {"code", "message"}}`.

Formato de un incidente:

```json
{ "id": 7, "code": "INC-0007", "event_type": "other", "custom_type": "Fuga de gas",
  "municipality": "Calamocha", "description": "Olor fuerte junto a la nave", "lat": 40.91, "lon": -1.29,
  "origin": "manual", "created_by": "op01", "created_at": "2026-12-17T10:02:00+01:00",
  "verification_status": "unverified", "verification_source": null, "verified_by": null, "verified_at": null,
  "closed_at": null, "closed_by": null, "closure_reason": null }
```

`lat` y `lon` son `null` si el incidente no está situado (solo podrá pasar en C).

- `GET /api/incidents` — solo abiertos; `GET /api/incidents?include_closed=true` — abiertos y
  cerrados. Orden: más recientes primero.
- `POST /api/incidents` (201) — entrada: `event_type`, `custom_type` (solo con `other`), `municipality`,
  `lat`, `lon`, `description` (opcional, máx. 500). Nace `unverified`, `origin = manual`.
  Validaciones: `lat`/`lon` dentro de la zona de trabajo (caja que contiene los municipios del Jiloca
  con margen; *el margen exacto lo decide quien lo construya*), municipio existente (422
  `unknown_municipality`), `custom_type` según el tipo (422).
- `POST /api/incidents/{id}/verification` — entrada: `status` (`confirmed` | `dismissed` |
  `unverified`), `source`, `reason`. Un incidente cerrado no cambia de verificación (409
  `incident_closed`). Pedir el estado que ya tiene: 409 `same_status`.
  *(Decisiones mías:)* se permite cualquier cambio entre los tres estados, para poder corregir un
  error. Confirmar exige `source` (regla de `CLAUDE.md`); descartar y volver a «sin comprobar»
  exigen `reason` (422 sin ellos). Cada cambio sobrescribe `verification_source`, `verified_by` y
  `verified_at` (al volver a «sin comprobar» se vacían); el historial completo queda en `audit_log`.
- `POST /api/incidents/{id}/close` — entrada: `reason` obligatorio (1–500). Ya cerrado: 409
  `incident_closed`.
- `POST /api/incidents/{id}/reopen` — entrada: `reason` obligatorio. No cerrado: 409
  `incident_open`. Borra `closed_at`, `closed_by` y `closure_reason`; el cierre anterior queda en
  `audit_log`.
- Incidente inexistente: 404.

Registro en `audit_log`, en la misma transacción que el cambio: `incident.created`,
`incident.verified` (con estado y fuente en los detalles), `incident.closed`, `incident.reopened`.

`docs/api-contract.md` se actualiza con estas rutas (sustituyen al `POST /api/incidents` del borrador,
que creaba el foco a partir de llamadas: eso pasa a C).

## Pantalla (Mapa)

```
+--------------------------------------------------+  +---------------------------+
|  [SIMULACIÓN]                                    |  | Incidentes   [ ] Ver cerrados
|                                                  |  | [+ Nuevo incidente]       |
|        (mapa IGN)                                |  |---------------------------|
|                (!) INC-0007  borde discontinuo   |  | INC-0007 Fuga de gas      |
|                                                  |  | Calamocha · Sin comprobar |
|     [fuego] INC-0003  borde continuo             |  | INC-0003 Incendio         |
|                                                  |  | Báguena · Confirmado      |
+--------------------------------------------------+  +---------------------------+
```

- **Crear:** «Nuevo incidente» pone el mapa en modo «pulsa donde está el incidente» (cursor de cruz,
  aviso de texto, Esc o «Cancelar» lo deshace). Tras pulsar, un formulario pide tipo (si es «Otro»,
  aparece el campo de texto), municipio (lista; *propuesta: preseleccionar el más cercano al punto
  pulsado, calculado en el navegador con las coordenadas de `municipalities`*) y descripción. Al
  guardar, el incidente aparece en el mapa y en la lista.
- **Marcador:** un icono por tipo (los iconos los elige quien lo construya, con el componente `Icon`
  que ya existe). El estado de verificación se distingue por color, trazo y texto: sin comprobar con
  borde discontinuo, confirmado con borde continuo, descartado atenuado y tachado en la lista. El
  texto del estado aparece siempre en la lista y en la ficha.
- **Ficha:** al pulsar un marcador o una fila se abre la ficha: código, tipo, municipio, descripción,
  estado, quién lo creó y cuándo, y los botones de los estados a los que puede pasar («Confirmar»,
  «Descartar», «Volver a sin comprobar»), «Cerrar incidente» (o «Reabrir» si está cerrado).
  *(Decisión mía:)* un incidente descartado sigue abierto, atenuado en el mapa y en la lista, hasta
  que alguien lo cierra (por ejemplo, con motivo «Falsa alarma»); así no desaparece sin un cierre
  explícito. Confirmar pide fuente; cerrar y reabrir piden motivo, con el mismo
  diálogo de confirmación que ya usa Administración.
- **Cerrados:** ocultos por defecto en mapa y lista. «Ver cerrados» los muestra en gris, con la
  etiqueta «Cerrado».
- La sección «Focos» de `MapPage` se sustituye por esta lista.
- Sin situar (solo en C): aparecerán en la lista con «Sin situar» y sin marcador. En A no se crean.

## Cómo sabremos que funciona

- Tests con `CsvSource` y la API (`pytest`): crear de cada tipo; «Otro» sin texto rechazado; texto
  con tipo fijo rechazado; municipio inexistente; punto fuera de la zona; confirmar sin fuente;
  cerrar sin motivo; cerrar dos veces; reabrir uno abierto; verificar uno cerrado; `code` con 4
  cifras; filtro de cerrados; cada acción deja su fila en `audit_log` con el usuario de la sesión.
- `npm run build` y `npm run lint` sin errores.
- Prueba real en el navegador contra Supabase: crear un incidente «Otro», confirmarlo, cerrarlo,
  verlo con «Ver cerrados» y reabrirlo; comprobar las filas en `audit_log`.

## Lo que queda para quien lo construya

Iconos de cada tipo, margen de la zona de trabajo, maquetación exacta de la ficha y el formulario,
y si la ficha es un panel lateral o un desplegable sobre el mapa.
