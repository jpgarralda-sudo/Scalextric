# Agrupación automática: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Un hilo del backend agrupa solo, cada 20 s, las llamadas que entran.

**Architecture:** `auto_grouping.run_once` reutiliza `call_grouping.group_call`; `start()` lo repite en un hilo; `main.py` lo arranca en `lifespan` si `AUTO_GROUP=on`.

**Tech Stack:** FastAPI lifespan, `threading`, CsvSource en los tests.

**Spec:** `docs/superpowers/specs/2026-12-17-auto-grouping-design.md`

## Global Constraints

- Intervalo: 20 s. Autor en auditoría: `ai`, con `requested_by: "auto"`.
- Los tests nunca arrancan el hilo contra la base: `tests/conftest.py` fija `AUTO_GROUP=off`.
- `AUTO_GROUP` se añade vacía a `.env.example`.

## Review Focus

1. Una llamada que falla no se reintenta en cada vuelta (gasto de API). → test en Task 1.
2. Una excepción inesperada no mata el hilo. → test en Task 1.
3. Otra persona agrupa la llamada mientras tanto (409): se ignora. → test en Task 1.

---

### Task 1: `backend/app/auto_grouping.py`

**Interfaces:**
- `INTERVAL_SECONDS = 20`
- `enabled() -> bool` — `AUTO_GROUP` (tras `load_dotenv`) igual a `on`, sin mayúsculas ni espacios.
- `run_once(source, failed: set[int], client=None) -> int` — llamadas agrupadas en esta vuelta.
- `start(source_factory=get_source, interval=INTERVAL_SECONDS) -> threading.Event` — el `Event` lo para.

- [ ] Tests (`tests/test_auto_grouping.py`): agrupa en orden de llegada; no reintenta una fallida; ignora `Conflict`; sin pendientes no llama a Claude; `enabled()` con on/off/vacío; el hilo sigue tras una excepción y para con el `Event`.
- [ ] FAIL → implementar → PASS → suite completa.
- [ ] `main.py`: `lifespan` que arranca y para el hilo si `enabled()`. `conftest.py`: `AUTO_GROUP=off`. `.env.example`: `AUTO_GROUP=`.
- [ ] Commit `feat(ai): group incoming calls automatically every 20 seconds`.

### Task 2: Web

- [ ] `MapPage.tsx`: cargar llamadas e incidentes al abrir y cada 20 s.
- [ ] `npm run build` y `npm run lint` sin errores.
- [ ] Commit `feat(web): refresh calls and incidents on the map every 20 seconds`.

### Task 3: Prueba real (Supabase y Claude)

- [ ] Con permiso del usuario: backend con `AUTO_GROUP=on`, `python -m app.send_call guion --velocidad 10`, comprobar en la base que las llamadas se agrupan solas y la puntuación con `app.evaluation`.
