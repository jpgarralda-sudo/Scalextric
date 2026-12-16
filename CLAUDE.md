# Scalextric: centro de emergencias del Jiloca

Web de **simulación** para el centro de emergencias de la comarca del Jiloca (Teruel, 40 municipios). Reúne en un solo sitio los recursos del centro (Inventario) y lo que ocurre sobre el terreno (Mapa), para decidir rápido y poder explicar por qué. Los dos apartados comparten la misma base de datos: si un camión sale desde el mapa, deja de figurar como libre en el inventario.

## Cómo trabajar

- Responde en español, con detalle, y justifica las decisiones de arquitectura y de librerías.
- Sin emojis ni relleno.
- Pide confirmación antes de hacer cambios grandes, reescribir o borrar código.
- Commits, nombres de variables, funciones, tablas y comentarios de código van en inglés.
- El texto que ve el usuario en la web va en español.
- No inventes datos, APIs ni resultados. Si no sabes algo, dilo y pregunta.

## Stack

Confirmado:

- Frontend: React con Vite y TypeScript.
- Backend: FastAPI (Python), con validación de entradas con Pydantic.
- Base de datos: Supabase (PostgreSQL).
- Mapa: Leaflet con cartografía del IGN (la atribución es obligatoria).

Propuesto, pendiente de confirmar:

- PostGIS para las consultas por distancia.
- SDK oficial de Anthropic para Claude.
- Server-Sent Events para la actualización en vivo.
- Despliegue en Vercel (frontend) y Render o Railway (backend).

## Estructura

```
frontend/   React + Vite + TypeScript
backend/    FastAPI
data/       datos de partida y guion de llamadas simuladas
```

## Reglas que no se pueden romper

- La pantalla deja claro que es una simulación: rótulo SIMULACIÓN visible en todas las vistas.
- Geografía y nombres de lugares reales del Jiloca. Llamadas, incendios, medios y personas, siempre ficticios. Ningún dato personal real.
- Nada militar.
- La IA propone y la persona decide: Claude no confirma focos, no envía medios y no publica avisos.
- Solo una persona puede confirmar un foco o un corte, indicando la fuente.
- Estados de verificación: sin comprobar, confirmado, descartado. Se distinguen por color, trazo y texto, nunca solo por color.
- Claude no genera coordenadas. El lugar citado se busca en el nomenclátor; si no está, queda sin situar.
- La prioridad la calcula código determinista con factores visibles. Claude solo la explica a partir de esos factores.
- Un vehículo con una avería abierta o la ITV caducada no se puede asignar.
- La dotación mínima se comprueba antes de enviar un vehículo.
- Cada cambio de estado y cada decisión quedan en `audit_log` con hora, autor y motivo.
- Si la IA falla o tarda, las llamadas siguen entrando sin agrupar y se pueden agrupar a mano.

## Fuera de la primera versión

Conexión con el 112 o con sistemas reales, predicción de la propagación del fuego y cálculo automático de rutas.

## Datos principales

Tablas: `calls`, `incidents`, `personnel`, `vehicles`, `equipment`, `maintenance_records`, `assignments`, `road_closures`, `public_alerts`, `audit_log`.

Estados de vehículos y personal: disponible, en camino, en intervención, de regreso, fuera de servicio.

## Secretos

- La clave de Anthropic y las credenciales de Supabase van en `.env`, nunca en el repositorio.
- La clave de Anthropic solo existe en el backend.
- Cada variable nueva se añade, sin valor, a `.env.example`.

## Comandos

Backend (PowerShell, desde `backend/`):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python load_db.py               # crea el esquema si falta y carga data/ en una base vacía
python create_users.py          # crea admin y usuarios de prueba si no existen (contraseñas: SEED_ADMIN_PASSWORD, SEED_USER_PASSWORD o aleatorias)
pytest                          # tests
uvicorn app.main:app --reload --port 8001   # servidor en http://127.0.0.1:8001 (salud: /health); el 8000 lo reserva Windows
```

Frontend (desde `frontend/`, con el backend en marcha en el 8001; Vite reenvía `/api` a él):

```bash
npm install
npm run dev      # web en http://localhost:5173
npm run build    # comprueba tipos y compila
npm run lint
```