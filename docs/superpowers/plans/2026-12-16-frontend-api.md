# Inventario de vehículos sobre la API: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La pantalla de vehículos lee y guarda su estado a través de `GET`/`PATCH /api/vehicles`.

**Architecture:** Vite reenvía `/api` al backend. `frontend/src/data/vehicles.ts` conserva su interfaz pública pero su almacén se llena con `fetch` y cada cambio de estado espera la respuesta del servidor. Las asignaciones (destino del envío) siguen en memoria.

**Tech Stack:** React 19, Vite 8, TypeScript, `fetch` nativo; FastAPI ya existente.

**Spec:** `docs/superpowers/specs/2026-12-16-frontend-api-design.md`

## Global Constraints

- Backend en `http://127.0.0.1:8001`; la web llama a rutas relativas `/api/...`.
- `actor` de cada `PATCH`: `'OP-01'` (operador ficticio, ya definido en `vehicles.ts`).
- Texto visible en español; código y comentarios en inglés.
- Sin dependencias nuevas. El frontend no tiene framework de tests: la comprobación es `npm run build`, `npm run lint` y prueba en el navegador.
- Rótulo SIMULACIÓN intacto (lo pone `Layout`, no se toca).

## Review Focus

1. Backend apagado al cargar: aviso en español, no pantalla en blanco ni lista vacía muda.
2. `PATCH` rechazado (422/404/500): el estado del desplegable vuelve al valor guardado y se ve el `detail.message`.
3. Envío cuyo `PATCH` falla: no se crea la asignación local (no aparece «Enviado a …»).
4. Dos cambios rápidos seguidos sobre el mismo vehículo: la pantalla termina mostrando lo que devolvió el último.
5. El pie de la lista ya no dice «Los cambios se pierden al recargar la página».

---

### Task 1: Proxy de Vite y almacén sobre la API

**Files:**
- Modify: `frontend/vite.config.ts`
- Modify: `frontend/src/data/vehicles.ts`
- Modify: `frontend/src/components/VehicleList.tsx`
- Modify: `CLAUDE.md` (sección Comandos, frontend)

**Interfaces:**
- Produces (en `vehicles.ts`):
  - `useVehicles(): Vehicle[]` — lista actual (vacía mientras carga).
  - `useVehiclesError(): string | null` — último error en español, o `null`.
  - `setVehicleStatus(id: number, status: ResourceStatus): Promise<boolean>` — `true` si el servidor lo guardó.
  - `sendVehicle(id: number, municipalityCode: string): Promise<void>` — `PATCH` a `en_route`; solo si devuelve `true` crea la asignación local.
  - `isFree`, `useAssignments`, `bases`, `municipalities`: sin cambios.

- [ ] **Step 1:** En `vite.config.ts`, añadir `server.proxy: { '/api': 'http://127.0.0.1:8001' }`.
- [ ] **Step 2:** En `vehicles.ts`, quitar la lectura de `vehicles.csv` y `personnel.csv`; al importar el módulo, lanzar una carga `fetch('/api/vehicles')` que rellena `vehicles` o pone el error «No se puede conectar con el servidor.» y llama a `emit()`.
- [ ] **Step 3:** `setVehicleStatus` hace `PATCH /api/vehicles/{id}` con `{ status, actor: ACTOR }`. Con `ok`, sustituye el vehículo por el devuelto, libera asignaciones (misma regla que hoy), borra el error y devuelve `true`. Si no, guarda `detail.message` (o el mensaje de conexión), hace `emit()` y devuelve `false`.
- [ ] **Step 4:** En `VehicleList.tsx`: mostrar el error de `useVehiclesError()` en un `<p role="alert">` encima de la lista; cambiar el pie a «Datos simulados. Todavía no se comprueban averías ni ITV. El destino del envío se pierde al recargar la página.».
- [ ] **Step 5:** En `CLAUDE.md`, sustituir «Frontend: pendiente…» por los comandos `npm install` y `npm run dev` (desde `frontend/`, con el backend en marcha en el 8001).
- [ ] **Step 6:** Ejecutar `npm run build` y `npm run lint` en `frontend/`. Esperado: sin errores.
- [ ] **Step 7:** Prueba manual con backend (`DATA_SOURCE=db`) y `npm run dev`: cambiar el estado de un vehículo, recargar y ver el cambio; enviar uno y ver «Enviado a …»; parar el backend, recargar y ver el aviso. Dejar los vehículos como estaban.
- [ ] **Step 8:** Commit en `main`: `feat(frontend): read and save vehicle status through the API`.
