# Agrupar llamadas y estimar dónde está cada emergencia (parte C de incidentes)

## Por qué

Llegan muchas llamadas sobre pocas emergencias: en el guion, 20 llamadas para 3 fuegos y 2 rumores
de corte. Leerlas una a una y cruzar a mano las direcciones es lento. Queremos que la IA lea cada
transcripción, la junte con las que hablan de lo mismo y que el código estime dónde está cada
emergencia, para que la persona solo tenga que revisar, corregir y decidir.

## Objetivos

1. Un botón «Analizar llamadas» procesa, por orden de llegada, todas las llamadas sin grupo (fase B).
2. Cada llamada acaba en un incidente (existente o nuevo) con el motivo escrito, o se queda sin grupo
   si la IA falla.
3. Cada incidente propuesto por IA muestra en el mapa su posición estimada: un punto o una zona con radio.
4. Una persona puede mover una llamada a otro incidente o sacarla de su grupo (agrupación a mano).
5. El mismo proceso por llamada se podrá lanzar al entrar cada llamada (fase A) sin rehacerlo.

## Fuera de esta versión

- Fase A (análisis automático al entrar cada llamada). Solo se deja preparado.
- Actualización en vivo (SSE): la página recarga tras cada acción propia y cada minuto, como hoy.
- Prioridad, envío de medios, tabla `road_closures` con tramo de carretera.
- Usar el viento (`data/wind.json`) o el peligro extraído para algo más que mostrarlo.

## Lo que lo haría un fracaso aunque funcione

- Que Claude dé coordenadas o grados. Solo da palabras; los números salen del código.
- Que la IA confirme, descarte o cierre un incidente. Sus incidentes nacen siempre «sin comprobar».
- Que un rumor de corte acabe dentro de un fuego.
- Que un fallo de Claude bloquee la entrada de llamadas o impida agruparlas a mano.
- Que se envíe `calls_answers.json` a Claude.

## Enfoques considerados

1. **Una sola consulta con todas las llamadas.** Más contexto, pero no sirve para la fase A y la
   respuesta crece con el número de llamadas. Descartado.
2. **Claude solo extrae y el código agrupa.** Predecible, pero no sabe agrupar llamadas sin dirección
   («huele a humo en Báguena», «no sabría decir dónde es»), que en el guion son 5. Descartado.
3. **Llamada a llamada, por orden de llegada (elegido).** Extraer (T38, ya hecho) → preseleccionar
   candidatos (`candidates.py`, ya hecho) → Claude elige entre los candidatos o propone uno nuevo (T42)
   → el código recalcula la posición (`triangulation.py`, ya hecho). La fase B es un bucle sobre este
   paso; la fase A es el mismo paso lanzado al recibir la llamada.

Comprobación previa: con las direcciones del texto leídas a mano y bien agrupadas, `locate_fire`
sitúa los tres fuegos del guion a 0,31, 0,06 y 0,33 km de la posición real.

## Diseño

### El paso por llamada (`backend/app/call_grouping.py`)

`group_call(call_id, actor)` hace, en este orden:

1. Si la llamada ya tiene incidente: 409 `call_already_grouped`.
2. **Extraer** con `call_extraction.extract_call(text)`. Se guarda en `calls.extraction` (el JSON
   de `ExtractedCall`) y `calls.observed_bearing` (el `bearing` que calcula el código).
3. **Clasificar** por lo extraído, sin Claude:
   - Corte: `"road_closure" in observed` y nada de `smoke`, `flames` ni `smell`.
   - Fuego: todo lo demás (incluido «solo olor»).
4. **Corte de carretera.** Se busca el lugar (`target_place`, si no `caller_place`) entre los nombres
   de `municipalities` (sin mayúsculas ni tildes). Si hay un incidente abierto de origen IA, tipo
   `road_closure`, en ese municipio, la llamada se une a él; si no, se crea uno nuevo situado en el
   punto del municipio. Si el lugar no está en la lista: incidente nuevo sin situar. No se pregunta a
   Claude.
5. **Fuego.** `find_candidates(call, incidents, calls)`:
   - Sin candidatos: incidente nuevo, sin preguntar a Claude.
   - Con candidatos: Claude recibe la llamada nueva (texto y extracción) y, por cada candidato, su id,
     su distancia en km y el texto y la extracción de sus llamadas. Devuelve
     `{incident_id: int | null, reason: str}` validado con `parse_with_claude`. Un `incident_id` que no
     esté entre los candidatos se trata como fallo de la IA.
   - `null`: incidente nuevo.
6. Escribe `calls.incident_id` y `calls.grouping_reason` (el motivo de Claude, o uno fijo del código:
   «Sin incidentes cercanos», «Mismo municipio que el corte ya abierto»…).
7. **Recalcula la posición** del incidente (ver abajo).
8. `audit_log`: `call.grouped` con autor `ai`, `details = {incident_id, requested_by, new_incident}` y
   el motivo; `incident.created` con autor `ai` si se creó.

Si Claude falla, tarda (timeout de 30 s del cliente) o devuelve algo no válido: la llamada queda sin
grupo, se registra `call.grouping_failed` con el error y la respuesta es 502 `ai_failed`. Nada a medias:
si la extracción salió bien se guarda, el resto no.

Los incidentes nuevos: `origin = 'ai'`, `created_by = 'ai'`, `verification_status = 'unverified'`,
`event_type` `fire` o `road_closure`, `description` = texto de la primera llamada (recortado a lo que
admita la columna), `municipality` = municipio más cercano al punto estimado (o el del corte).

### Posición de un incidente de origen IA

Solo para `origin = 'ai'`; los creados a mano conservan el punto que puso la persona.

- Fuego: `locate_fire` con las llamadas del incidente que tienen posición (posición de quien llama +
  `observed_bearing`). Sin ninguna llamada con posición: sin situar (`lat`/`lon` nulos).
- Corte: el punto del municipio, fijo.
- Se guarda el centro en `estimated_zone` (como hoy) y el radio en una columna nueva
  `estimated_radius_m` (0 = punto). Migración `007_incident_radius.sql`.
- Se recalcula tras agrupar una llamada y tras mover una llamada a mano (los dos incidentes afectados).
  El cambio de posición va al `audit_log` como `incident.relocated` con la posición anterior y la nueva.

### API

- `POST /api/calls/{id}/group` — cualquier usuario con sesión. Ejecuta el paso. Respuestas: 200 con la
  llamada actualizada, 404, 409 `call_already_grouped`, 502 `ai_failed`.
- `PUT /api/calls/{id}/incident` — cualquier usuario con sesión. Cuerpo
  `{incident_id: int | null, reason: str | null}`. Mueve la llamada a otro incidente abierto o la deja
  sin grupo. `grouping_reason` pasa a «Agrupada a mano» + motivo. Audit `call.regrouped` con autor la
  persona, incidente anterior y nuevo. 404 si no existe la llamada o el incidente; 409 si el incidente
  está cerrado.
- `GET /api/incidents` añade `radius_m` (0 = punto, null = sin situar).

### Web

- Mapa, panel de llamadas: botón «Analizar llamadas (N pendientes)». Al pulsarlo, la web llama a
  `POST /api/calls/{id}/group` para cada llamada sin grupo, de la más antigua a la más reciente, una
  detrás de otra, y muestra «Analizando 7 de 20…». Un fallo no para el bucle; al final: «18 agrupadas,
  2 sin agrupar (la IA no respondió)». Recarga llamadas e incidentes.
- Cada llamada del panel muestra su incidente («Incidente 4») o «Sin agrupar», y el motivo.
- Cada llamada tiene un selector «Mover a…» con los incidentes abiertos y «Sin agrupar», y un campo de
  motivo opcional.
- Incidente de origen IA en el mapa: rótulo «Propuesto por IA · sin comprobar»; si es zona, un círculo
  con el radio y trazo discontinuo; si es punto, el icono de siempre. El texto dice «Posición estimada
  a partir de N llamadas», para que no se lea como un dato confirmado.

### Cómo sabremos que funciona

1. Tests con Claude simulado (como `test_call_extraction.py`) para: sin candidatos → nuevo; candidato
   elegido; `null` → nuevo; id fuera de candidatos → fallo; Claude falla → sin grupo y 502; corte que
   se une a otro del mismo municipio; corte nunca mezclado con fuego; recálculo de posición;
   agrupación a mano y su audit.
2. Script manual `python -m app.check_grouping`: pasa las 20 llamadas del guion por el proceso con el
   Claude real en una fuente en memoria, escribe el JSON de grupos y lo puntúa con `app.evaluation`.
   Objetivo: los 3 fuegos sin mezclar, ningún corte dentro de un fuego, y cada posición a menos de 1 km
   del foco real.
3. Prueba en la web: cargar las llamadas de prueba, analizar, mover una llamada a mano.

## Decisiones tomadas por Claude (revisables)

- Clasificar corte o fuego por la extracción, sin otra consulta a Claude.
- Los cortes se agrupan por municipio en código, no por Claude.
- El bucle de la fase B lo hace la web, llamada a llamada, para que cada petición sea corta y se vea el
  progreso. Si dos personas pulsan a la vez, la segunda recibe 409 en las llamadas ya agrupadas; dos
  peticiones simultáneas sobre la misma llamada podrían crear dos incidentes (aceptado en la simulación).
- Autor `ai` en `audit_log` con `requested_by` en los detalles.
- Un incidente de origen IA que se queda sin llamadas no se borra: queda sin situar y una persona lo
  descarta o lo cierra.
- La búsqueda de lugares en el nomenclátor completo (T39) no entra: hay topónimos repetidos y la
  posición de quien llama ya basta para el fuego.
