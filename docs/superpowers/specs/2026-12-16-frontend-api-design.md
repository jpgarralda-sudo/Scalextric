# Conectar el inventario de vehículos con la API

## Por qué

Los cambios de estado de los vehículos se hacen hoy en memoria del navegador y se pierden al
recargar. El proyecto exige que Inventario y Mapa compartan la base de datos.

## Objetivo

La lista de vehículos se lee de `GET /api/vehicles` y cada cambio de estado (incluido «Enviar a
emergencia», que pone el vehículo en `en_route`) se guarda con `PATCH /api/vehicles/{id}`.

## Fuera de alcance

- Guardar el destino del envío: la tabla `assignments` exige una incidencia y no existen hasta T30.
- Rutas para municipios, bases o personal: siguen leyéndose de los CSV (datos fijos).
- Actualización en vivo entre pestañas o usuarios (SSE, propuesto aparte).

## Enfoques considerados

- **A (elegido):** el envío guarda el estado en la base de datos; el municipio de destino queda en
  memoria del navegador hasta T30. Mínimo cambio y sin tocar el esquema.
- B: cambiar `assignments` para aceptar un municipio y añadir una ruta. Descartado: trabajo que se
  deshace con T30.
- C: quitar el selector de municipio. Descartado: la pantalla pierde información.

## Diseño

- `vite.config.ts`: proxy de `/api` a `http://127.0.0.1:8001` (sin URL configurable ni CORS).
- `frontend/src/data/vehicles.ts`: mantiene la misma interfaz (`useVehicles`, `useAssignments`,
  `setVehicleStatus`, `sendVehicle`, `isFree`), así `VehicleList` apenas cambia.
  - Carga inicial con `fetch('/api/vehicles')`.
  - Cambio de estado: `PATCH` con `actor: 'OP-01'`; la lista se actualiza con el vehículo que
    devuelve el servidor, no antes (la pantalla muestra lo que de verdad está guardado).
  - Las asignaciones (destino) siguen en memoria, como ahora.
- Errores: si la API no responde o devuelve error, la pantalla muestra en español el mensaje
  (`detail.message` cuando existe) y el estado no cambia.
- `crew_count` pasa a ser el que calcula el servidor (cuenta todo el personal asignado; hoy no
  hay nadie fuera de servicio, así que el número no cambia).

## Cómo sabremos que funciona

1. `npm run build` y `npm run lint` sin errores; `pytest` sigue en verde.
2. Con backend (`DATA_SOURCE=db`) y frontend arrancados: cambiar el estado de un vehículo,
   recargar la página y ver que el cambio sigue; el mismo cambio aparece en `/api/vehicles`.
3. Con el backend parado, la pantalla muestra un aviso en vez de quedarse en blanco.
