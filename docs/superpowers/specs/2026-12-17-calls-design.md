# Llamadas de prueba en el mapa

## Por qué

Los operadores tienen que ver las llamadas que entran: qué dice quien llama (transcripción, sin
audio) y desde dónde llama, en el mapa. Para probar y enseñar la plataforma hacen falta llamadas
ficticias que se puedan cargar de golpe. El mapa muestra solo lo reciente; lo antiguo queda en un
historial consultable.

## Objetivos

- Un administrador carga de una vez las 20 llamadas ficticias de `data/calls.json`.
- Cualquier operador con sesión ve las llamadas: código, hora y transcripción completa.
- Cada llamada con posición aparece en el mapa, en la posición de quien llama.
- El mapa y la lista por defecto muestran solo las llamadas de las últimas 24 horas.
- Las más antiguas no se borran: «Ver historial» las muestra todas.

## Fuera de este trabajo

- Llegada de llamadas en tiempo real o una a una (simulador con reloj).
- Agrupar llamadas en incidentes, extracción con IA, situar el lugar mencionado en el texto
  (nomenclátor), cruce de rumbos (rama `cruce`) y evaluación (rama `evaluacion`).
- Audio, edición o borrado de llamadas.
- Actualización en vivo (SSE).

## Antipatrones

- Borrar llamadas para quitarlas del mapa: el historial debe quedar completo.
- Situar una llamada en un punto que no venga de los datos de la llamada (nada se inventa ni se calcula).
- Cargar llamadas de prueba sin que quede quién y cuándo en `audit_log`.

## Enfoques considerados

1. **Botón en Administración que carga `data/calls.json` (elegido).** Una ruta solo para
   administradores. Funciona igual en modo CSV y base de datos, se puede repetir y queda registrado.
2. Script de terminal como `create_users.py`. Descartado: no llega a la memoria del servidor en modo
   CSV y obligaría a un segundo mecanismo.
3. Carga automática al arrancar. Descartado: cada reinicio añadiría llamadas a la base compartida.

## Punto de partida: la rama `feat/calls-api` (Víctor)

Ya implementa `POST /api/calls` y `GET /api/calls` (con sesión, ambos modos de datos, tests, registro
`call.received`, horas devueltas en hora de Madrid, código repetido → 409 `call_code_taken`). Se
fusiona en `llamadas` antes de empezar (acordado con Víctor: no abrirá su propia PR); los conflictos (`data_source.py`, `main.py`) son de
adiciones contiguas a las de incidentes. Sus tests se conservan.

La tabla `calls` (migración 001) ya tiene lo necesario: `code` único, `received_at`, `text`,
`caller_location`. **No hay migración.**

## Datos y reglas

- **Ventana del mapa:** una llamada es «reciente» si `received_at >= ahora - 24 h`. Es un filtro en
  la consulta; nada se borra.
- **Carga de prueba:** lee `data/calls.json` (20 llamadas: `id`, `time`, `caller_lat`, `caller_lon`,
  `text`).
  - Horas: se conserva la separación entre llamadas y la última queda en «ahora»:
    `received_at = ahora - (hora_de_la_última - hora_de_esta)`.
  - Código: `f"{id}-{ahora:%d%m-%H%M}"` en hora de Madrid, p. ej. `C01-1712-1830`. *(Decisión mía:)*
    el código del guion es siempre lo que va antes del primer `-` (`C01`); así quien prepare el
    fichero de entrada de `app.evaluation` (rama `evaluacion`, que espera claves `C01`…`C20`) puede
    recuperarlo sin columna nueva. Se documenta en `docs/api-contract.md`. Cargar dos veces
    en el mismo minuto → 409 `seed_already_loaded` («Las llamadas de prueba ya se han cargado en este
    minuto.»), sin guardar ninguna.
  - Posición: la de `calls.json`, tal cual.
  - Todo o nada: las 20 se guardan en una sola transacción (`DbSource`) o ninguna (`CsvSource`
    comprueba los códigos antes de añadir).
  - `audit_log`: una fila `call.received` por llamada (como ya hace `create_call`) y una fila
    `calls.seeded` con `details = {"count": 20}` y el motivo opcional.
- Llamadas sin posición (las admite la API de Víctor): en la lista con «Sin situar», sin punto en el mapa.

## API

- `GET /api/calls` — pasa a devolver solo las últimas 24 h; `GET /api/calls?include_history=true`
  devuelve todas. Orden: más recientes primero (como ya hace).
  *shortcut aceptado: sin paginación; con pocas cargas de prueba basta. Paginar cuando el historial crezca.*
- `POST /api/admin/calls/seed` (solo administradores, 201) — entrada: `reason` opcional (máx. 500,
  como el resto de acciones de administración). Salida: `{"count": 20}`. Errores: 409
  `seed_already_loaded`.
- Nuevo método de datos en ambos orígenes: `seed_calls(calls: list[dict], actor: str, reason: str | None) -> int`.
  La lectura de `calls.json` y el cálculo de horas y códigos se hacen una vez, fuera de los orígenes,
  para que CSV y base de datos reciban lo mismo.
- `docs/api-contract.md` se actualiza (sección de llamadas).

## Pantallas

### Mapa

```
+-------------------------------------------+  +---------------------------+
|  (mapa IGN)                               |  | Incidentes ...            |
|     (tel) C01-1712-1830                   |  |---------------------------|
|           (tel)    (!) INC-0007           |  | Llamadas (últimas 24 h)   |
|                                           |  | [ ] Ver historial         |
+-------------------------------------------+  | C20-1712-1830 · 18:30:00  |
                                               |  «Llamo otra vez desde…»  |
                                               | C19-1712-1830 · 18:29:10  |
                                               +---------------------------+
```

- Cada llamada reciente con posición es un punto pequeño con icono de teléfono (`phone`, ya existe),
  claramente distinto de los incidentes en forma y tamaño, en la posición de quien llama.
- *(Decisión mía:)* varias llamadas desde el mismo punto exacto (en el guion, 5 desde el mismo punto
  de Báguena; hay unas 11 posiciones distintas para 20 llamadas) se dibujan como **un solo punto**
  con un número si son más de una, y su tooltip lista los códigos y horas de todas. No se separan ni
  se desplazan: la posición es la de los datos. La lista del panel es donde se lee cada una.
- Panel «Llamadas» debajo del de incidentes: código, hora (HH:MM:SS, hora de Madrid) y transcripción
  completa. «Ver historial» muestra todas; las de más de 24 h llevan la etiqueta «Fuera del mapa
  (más de 24 h)».
- Pulsar una llamada la resalta en el mapa (como la selección de incidentes); si comparte punto, se
  resalta ese punto común. Pulsarla otra vez la quita. Una llamada fuera del mapa o sin situar no resalta nada.
- Las llamadas se cargan al iniciar sesión y se recargan al abrir la página Mapa y tras la carga de
  prueba. Lista vacía: «No hay llamadas en las últimas 24 horas.»
- La sección «Llamadas» de la lista «En preparación» de `MapPage` desaparece.

### Administración

- Sección «Llamadas de prueba» con el texto «Carga las 20 llamadas ficticias del guion, con la
  última a la hora actual.» y el botón «Cargar llamadas de prueba».
- Pide confirmación con el diálogo que ya usa Administración (motivo opcional). Al terminar muestra
  «Se han cargado 20 llamadas.» o el error.

## Cómo sabremos que funciona

- Tests (`pytest`, `CsvSource`) además de los de Víctor: la carga guarda 20 llamadas con códigos
  `C01-…`, la última a la hora actual y la separación del guion conservada; segunda carga en el mismo
  minuto → 409 y sigue habiendo 20; solo administradores (403 para un operador); `audit_log` con 20
  `call.received` y un `calls.seeded`; `GET /api/calls` oculta una llamada de hace 25 h y
  `include_history=true` la muestra.
- Comprobación contra Supabase de `seed_calls` y del filtro de 24 h.
- `npm run build` y `npm run lint` sin errores.
- Prueba en el navegador (la hace el usuario): cargar desde Administración, ver unos 11 puntos (los
  que comparten posición van juntos, con número) y las 20 llamadas en la lista de Mapa, resaltar una llamada, «Ver historial».

## Lo que queda para quien lo construya

Colores y tamaño exactos del punto de llamada, maquetación del panel, y cómo se crea en los tests una
llamada «de hace 25 h» (por ejemplo, con `received_at` directo en el origen CSV).
