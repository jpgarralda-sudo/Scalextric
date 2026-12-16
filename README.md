# Scalextric: centro de emergencias del Jiloca

> **SIMULACIÓN.** Este proyecto no está conectado al 112 ni a ningún sistema real. Las llamadas, los incendios, los medios y las personas son ficticios.

Web de simulación para el centro de emergencias de la comarca del Jiloca (Teruel, 40 municipios). Reúne en un solo sitio:

- **Inventario**: los recursos del centro (personal, vehículos, material y mantenimiento).
- **Mapa**: lo que ocurre sobre el terreno (llamadas, incidentes, cortes de carretera y avisos).

Los dos apartados comparten la misma base de datos: si un vehículo sale desde el mapa, deja de figurar como disponible en el inventario.

## Principios

- La IA propone y la persona decide. Claude no confirma focos, no envía medios y no publica avisos.
- Claude no genera coordenadas. Los lugares se buscan en el nomenclátor; si no aparecen, el aviso queda sin situar.
- La prioridad la calcula código determinista con factores visibles. Claude solo la explica.
- Un vehículo con una avería abierta o la ITV caducada no se puede asignar, y la dotación mínima se comprueba antes de enviarlo.
- Cada cambio de estado y cada decisión quedan registrados con hora, autor y motivo.
- Si la IA falla, las llamadas siguen entrando y se pueden agrupar a mano.

## Stack

| Parte | Tecnología |
|---|---|
| Frontend | React, Vite y TypeScript |
| Mapa | Leaflet con cartografía del IGN (con su atribución obligatoria) |
| Backend | FastAPI (Python) con Pydantic |
| Base de datos | Supabase (PostgreSQL) |
| IA | Claude (API de Anthropic), solo desde el backend |

## Estructura

```
frontend/   React + Vite + TypeScript
backend/    FastAPI
data/       datos de partida y guion de llamadas simuladas
docs/       documentación del proyecto
```

## Puesta en marcha

Pendiente: se completará cuando existan el backend y el frontend.

Las claves (Anthropic y Supabase) van en un archivo `.env` que nunca se sube al repositorio. La lista de variables necesarias estará en `.env.example`.

## Fuera de la primera versión

Conexión con el 112 o con sistemas reales, predicción de la propagación del fuego y cálculo automático de rutas.
