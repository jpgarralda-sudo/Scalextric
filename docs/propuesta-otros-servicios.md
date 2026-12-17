# Propuesta: otros servicios además de bomberos

Estado: propuesta para debatir. No hay código, migraciones ni datos cambiados.
Fecha: 2026-12-17.

Recordatorio: es una simulación. Las unidades, los indicativos y las personas son ficticios; los lugares y los
tipos de servicio son reales.

## 1. Qué servicios añadir

En Aragón, el **112 SOS Aragón** recibe la llamada y coordina a policía, sanitarios, bomberos y servicios
públicos ([aragon.es](https://www.aragon.es/-/centro-de-emergencias-112-de-aragon)). Las urgencias
sanitarias las coordina aparte el **061 Aragón**
([aragon.es](https://www.aragon.es/sanidad-profesionales/centros-sanitarios/061-aragon-urgencias-y-emergencias-anitarias)).
Scalextric los junta en un solo centro. Es una simplificación de la simulación y habría que decirlo en la demo.

1. **Bomberos (lo que ya hay).** Parques de la Diputación de Teruel y la base del INFOAR en Lechago (ver
   `data/SOURCES.md`). Actúan en incendios, rescates, derrumbes, inundaciones y excarcelaciones en accidentes.
2. **Sanitario (061 Aragón).** Hay ambulancias de soporte vital básico (SVB: técnicos, sin médico) y avanzado
   (SVA: con personal médico o de enfermería) (misma página del 061). Actúan con heridos, en accidentes de
   tráfico, en rescates y acompañando a los bomberos en incendios con personas dentro.
   - **No encontrado**: en ninguna fuente oficial he visto qué ambulancias hay en el Jiloca ni dónde está
     su base. Un artículo de prensa con datos de un sindicato habla de 10 SVB, 3 UME y 2 UVI en la
     provincia ([lacomarca.net](https://www.lacomarca.net/teruel-existe-pide-dga-reconvertir-ambulancias-convencionales-en-soporte-vital-basico-no-perder-servicios/));
     aquí UME significa unidad médica de emergencias, no la unidad militar. No es una fuente oficial: las
     unidades y su base en la simulación serían inventadas, y así se diría.
3. **Policía (civil).** Actúa en el tráfico y los cortes dentro de los pueblos, en evacuaciones y para
   asegurar la zona.
   - **Guardia Civil: es de naturaleza militar.** La Ley Orgánica 2/1986 la define en su artículo 9 como
     «instituto armado de naturaleza militar»
     ([BOE](https://www.boe.es/buscar/act.php?id=BOE-A-1986-6859)). En el medio rural es la que se ocupa de
     la seguridad y del tráfico interurbano, pero según las reglas del proyecto queda fuera.
   - **Alternativa propuesta**: una policía local ficticia. Calamocha ha convocado plazas de Policía Local
     ([oposiciones.es](https://oposiciones.es/convocatorias/2-plazas-de-policia-local-en-el-ayuntamiento-de-calamocha/),
     no oficial), pero no he encontrado en ninguna fuente oficial cuántos agentes tiene.
   - La Unidad de Policía Nacional adscrita a Aragón no encaja: se dedica sobre todo a vigilar edificios y
     a proteger personalidades del Gobierno de Aragón
     ([interior.gob.es](https://www.interior.gob.es/opencms/es/detalle/articulo/Interior-y-el-Gobierno-de-Aragon-acuerdan-la-adscripcion-de-una-unidad-de-150-policias-nacionales-a-la-comunidad-autonoma/)).
4. **Mantenimiento de carreteras.** Actúa en cortes, nieve, desprendimientos y limpieza de la calzada tras
   un accidente. Quién actúa depende de quién es dueño de la carretera, y eso ya está en el campo
   `road_type` de `data/roads.geojson` (IGR-RT, CNIG):
   - `national` (3 carreteras) y `motorway` (1, la A-23): el Estado, a través de la Demarcación de
     Carreteras del Estado en Aragón. Ejemplo: obras de emergencia en la A-23 en Teruel Norte
     ([BOE-B-2026-24302](https://www.boe.es/boe/dias/2026/07/16/pdfs/BOE-B-2026-24302.pdf)).
   - `regional` (9): el Gobierno de Aragón. No he buscado su organización de conservación.
   - `provincial` (38): la Diputación de Teruel, que además tiene un plan de vialidad invernal (quitar
     nieve y echar sal en invierno)
     ([lacomarca.net](https://www.lacomarca.net/dpt-activa-nueva-campana-vialidad-invernal-presupuesto-600-000-euros/amp/),
     prensa).
5. **Protección Civil (voluntariado).** Existe una Agrupación de Voluntarios de Protección Civil del Jiloca
   con sede en Calamocha
   ([aragon.es](https://www.aragon.es/-/agrupaciones-de-voluntarios-de-proteccion-civil-en-aragon)). Ayuda
   con la logística, las evacuaciones, el control de accesos y los albergues. Cada comarca tiene que tener
   un plan de protección civil
   ([aragon.es](https://www.aragon.es/-/planes-comarcales-y-municipales-en-aragon)).

**Fuera** de la propuesta:
- La UME (Unidad Militar de Emergencias), porque es militar.
- Los servicios municipales de agua y luz: no he buscado fuentes.
- Los hospitales.

## 2. Diseños de base de datos

Hoy `vehicles.type` y `personnel.role` son texto libre y no hay nada que diga a qué servicio pertenece cada
uno.

Dos términos que salen abajo:
- Una **migración** es un fichero SQL numerado que cambia el esquema (la estructura de las tablas).
- Un **CHECK** es una regla que la base comprueba en cada fila; por ejemplo, que un valor sea de una
  lista cerrada.

**A. Una columna `service` en `vehicles` y `personnel` (con CHECK).**
- Ventajas: es el cambio más pequeño, no hace falta ningún JOIN (consulta que une dos tablas) y los datos
  que ya hay pasan a `fire` con un valor por defecto.
- Inconvenientes: añadir un servicio nuevo obliga a hacer otra migración para cambiar el CHECK. La lista
  de qué servicio acude a qué tipo de incidente vive en el código.
- Esfuerzo: bajo, unos 2 o 3 días con los tests y las pantallas.

**B. Una tabla `services` y una clave foránea `service_id`** (columna que apunta a una fila de otra tabla),
más una tabla `service_event_types` para saber qué servicio acude a qué incidente.
- Ventajas: un administrador puede añadir servicios desde la web, sin migraciones.
- Inconvenientes: más tablas, más JOIN, otra pantalla de administración y otra ruta para mantener las
  tablas, y CsvSource tiene que imitarlo todo.
- Esfuerzo: medio, de 4 a 6 días.

**C. Una tabla por servicio** (`ambulances`, `patrols`...).
- Ventajas: cada tabla tiene solo sus columnas (por ejemplo, el agua solo en bomberos).
- Inconvenientes: hay que repetir la ITV, las averías, la dotación y las asignaciones en cada tabla, y
  `assignments` necesitaría una clave por cada tipo.
- Esfuerzo: alto. No lo recomiendo.

**Recomendación: A.** Los servicios son pocos y estables, y una migración por servicio nuevo es un coste
aceptable. Además, la regla de qué servicio acude a qué incidente queda en código determinista, a la vista
y con tests, que es lo que ya pide el proyecto para la prioridad. Si más adelante el equipo quiere
gestionar los servicios desde la web, se puede pasar de A a B con otra migración sin perder datos.

## 3. El diseño A en detalle

**Migración nueva `008_services.sql`** (las existentes no se tocan):
- `vehicles.service` y `personnel.service`: `text not null default 'fire'`, con un CHECK que solo admite
  `fire`, `health`, `police`, `roads` y `civil_protection`.
- Sin columna en `bases`: una base puede tener varios servicios, y los suyos se deducen de sus vehículos
  y de su personal.
- `equipment` se deja igual en esta versión.

**Cómo se migran los datos sin perder nada:** con `default 'fire'`, Postgres rellena las filas que ya
existen (los 12 vehículos y las 15 personas) con `fire` al añadir la columna. No se borra ni se recrea
nada. El helicóptero y los agentes de protección de la naturaleza (APN) del INFOAR también quedarían en
`fire`; está entre las decisiones del punto 5. En `data/vehicles.csv` y `personnel.csv` se añade la columna
`service`, y CsvSource usa `fire` si falta.

**Reglas actuales y si sirven para los demás servicios:**
- **Averías e ITV**: sirven igual para todos. Ojo: un helicóptero no pasa la ITV, tiene su propia
  revisión aeronáutica. Ese problema ya existe hoy.
- **Dotación mínima por número de personas** (`min_crew`): sirve para todos. Pero una SVA necesita
  personal sanitario concreto, no solo dos personas. Habría que adaptarla a una dotación por perfil
  (fase 4).
- **Una persona solo puede ir en un vehículo de su mismo servicio**: regla nueva, en el código de
  `update_personnel`.
- **Agua** (`water_capacity_l`): solo tiene sentido en bomberos. Para el resto valdría 0 y la pantalla no
  la mostraría.
- **Candidatos y agrupación de llamadas** (`candidates.py`, `call_grouping.py`): ahora solo trabajan con
  fuegos y cortes. Si la IA tiene que detectar heridos o accidentes, hay que ampliar la extracción
  (fase 4).
- **Prioridad**: sus factores (viento, población en riesgo) son de incendios. Cada servicio necesitaría
  los suyos.
- **audit_log y «la IA no envía medios»**: no cambian.

**Qué servicio acude a qué incidente** (sugerencia; quien decide es la persona). Es un diccionario en el
código, con su test:
- `fire`: bomberos, y sanidad si hay personas.
- `traffic_accident`: bomberos, sanidad, policía y carreteras.
- `rescue` y `collapse`: bomberos y sanidad.
- `flood`: bomberos, protección civil y carreteras.
- `road_closure`: policía y carreteras.

**Qué habría que tocar:**
- Backend:
  - `vehicles.py`: campo `service` y filtro `?service=`.
  - `admin_resources.py`: crear y editar con `service`.
  - `data_source.py`: `_VEHICLE_SELECT`, la carga del CSV, `update_personnel`.
  - `load_inventory.py`.
  - `docs/api-contract.md`.
- Frontend:
  - `types/inventory.ts`.
  - `VehicleList.tsx`: filtrar por servicio y ocultar el agua fuera de bomberos.
  - `InventoryPage.tsx`.
  - `ResourceAdmin.tsx` y `AdminPage.tsx`: desplegable para elegir el servicio.
  - `IncidentPanel.tsx`: servicios sugeridos.
  - `iconShapes.ts`: un icono por servicio, que no se distinga solo por el color.
- Tests:
  - Hay que tocar `test_vehicles`, `test_admin_resources`, `test_admin_personnel` y
    `test_load_inventory`.
  - Tests nuevos: que no se pueda mezclar personal y vehículo de distinto servicio, y el diccionario de
    servicios sugeridos.

## 4. Plan por fases

1. **Fase 0, para la demo.**
   - Migración 008.
   - Datos inventados: 2 ambulancias SVB, 1 patrulla de policía local, 1 camión de carreteras y 1 vehículo
     de protección civil, cada uno con su dotación.
   - Inventario filtrable por servicio.
   - En la demo se ve que la ITV, las averías y la dotación también bloquean una ambulancia.
2. **Fase 1.** Servicios sugeridos en el panel del incidente según su tipo.
3. **Fase 2.** Asignaciones (T35) para cualquier servicio, con las comprobaciones de envío.
4. **Fase 3.** Carreteras: cada corte se une a su carretera de `roads.geojson` y se sugiere el dueño de
   esa carretera.
5. **Fase 4.** Dotación por perfil (SVA), detección de heridos y accidentes por parte de la IA, y
   prioridad por servicio.

Fuera hasta nuevo aviso:
- La conexión real con el 061 y el 112.
- El cálculo de rutas.
- Los hospitales.
- El material (`equipment`) por servicio.
- Cualquier cuerpo militar.

## 5. Decisiones del equipo

1. Qué servicios entran y cómo se llaman en pantalla.
2. Policía: policía local ficticia (lo que propongo) o un cuerpo civil genérico sin nombre real.
3. INFOAR y APN: dentro de `fire` o en un servicio forestal aparte.
4. Si aceptamos explicar en la demo que juntamos el 112 y el 061 en un solo centro.
5. Diseño A (columna) o B (tabla `services`).
6. Dotación de las ambulancias: por número de personas al principio y por perfil más adelante, o por
   perfil desde el principio.
7. Qué hacer con la ITV del helicóptero: no aplicarla o sustituirla por su revisión aeronáutica.
8. Dónde situar las bases inventadas (sanitaria, policial, protección civil), dejando claro que la
   ubicación es supuesta.
