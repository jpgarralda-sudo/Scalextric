# Agrupación automática de llamadas (fase A)

## Por qué

Las emergencias se generan con `python -m app.send_call`, que escribe en la base sin pasar por el
backend. El centro debe reaccionar solo: cada llamada que entra se agrupa sin pulsar «Analizar llamadas».

## Enfoques

- A. El script agrupa tras guardar. Descartado: solo cubre el script y nadie agrupa si se cierra.
- **B. Vigilante en el backend (elegido).** Cubre cualquier entrada (script, web, carga del guion) y
  respeta el orden de llegada.
- C. `LISTEN/NOTIFY` de PostgreSQL. Descartado: más complejo y solo con la base.

## Diseño

- `backend/app/auto_grouping.py`: un hilo que cada **20 s** busca las llamadas de las últimas 24 h sin
  agrupar y llama a `call_grouping.group_call(..., requested_by="auto")` una a una, de la más antigua a
  la más reciente.
- Una llamada cuyo intento falla (`GroupingError`) se anota en memoria y no se reintenta mientras el
  backend siga en marcha: queda para el botón o para agruparla a mano. Las demás siguen entrando.
- Un error inesperado (base caída) se registra y el hilo sigue en la siguiente vuelta.
- Interruptor `AUTO_GROUP` (`on` lo enciende; apagado por defecto), vacío en `.env.example`. Los tests
  lo fuerzan a `off`.
- Arranca y para con el ciclo de vida de FastAPI (`lifespan`).
- Web: el mapa recarga llamadas e incidentes cada 20 s.

## Decisiones tomadas por Claude

- Solo las últimas 24 h, para no procesar el historial al encenderlo.
- Un único proceso de backend: con varios, cada uno tendría su vigilante (anotado como `shortcut:`).
- Los fallos se olvidan al reiniciar el backend: entonces se reintentan una vez.
