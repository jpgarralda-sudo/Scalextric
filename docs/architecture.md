# Arquitectura de Scalextric

> **SIMULACIÓN.** Este proyecto no está conectado al 112 ni a ningún sistema real.

Este documento describe lo que hay hoy en la rama `main`, no lo que se prevé. Los diagramas están en Mermaid: GitHub los dibuja solo y se editan como texto.

Las líneas continuas son piezas conectadas y en uso. Las líneas de puntos, con la etiqueta "sin conectar", son código que existe y tiene pruebas, pero que ninguna ruta de la API usa todavía.

## 1. Visión general

```mermaid
flowchart TB
    persona(["Operador del centro de emergencias"])

    subgraph navegador["Navegador: React + Vite + TypeScript"]
        paginas["Páginas<br/>Login, Inventario, Mapa, Admin"]
        datos["Capa de datos (src/data)<br/>api, session, reference, vehicles,<br/>incidents, calls, admin"]
        mapa["Mapa Leaflet"]
    end

    ign[("IGN: mapa base WMTS<br/>CC BY 4.0 scne.es")]

    subgraph backend["Backend: FastAPI (Python 3.12)"]
        guardia{"Sesión válida?<br/>auth.current_user<br/>(admin: require_admin)"}
        rutas["Rutas /api<br/>auth, reference, vehicles, incidents,<br/>calls, equipment, admin, admin_resources"]
        fuente["data_source.get_source<br/>(variable DATA_SOURCE)"]
        puros["Lógica pura<br/>candidates (T41), triangulation (T40),<br/>evaluation (T44, por línea de comandos)"]
        claude["claude_client<br/>(clave solo en el backend)"]
    end

    csv[("CsvSource<br/>data/*.csv, en memoria,<br/>se pierde al reiniciar")]
    db[("DbSource<br/>Supabase PostgreSQL<br/>migraciones 001 a 006")]
    anthropic[("API de Anthropic")]

    persona --> paginas
    paginas --> datos
    paginas --> mapa
    mapa -->|"teselas"| ign
    datos -->|"/api + cookie de sesión"| guardia
    guardia --> rutas
    rutas --> fuente
    fuente -->|"DATA_SOURCE=csv (por defecto)"| csv
    fuente -->|"DATA_SOURCE=db"| db
    claude -.->|"sin conectar"| anthropic
    rutas -.->|"sin conectar"| puros
    rutas -.->|"sin conectar"| claude
```

En desarrollo, Vite reenvía `/api` al backend (puerto 8001). En producción lo hace el Ingress de Kubernetes (ver el apartado 4).

## 2. Backend

Cada archivo de `backend/app/` tiene una responsabilidad:

| Archivo | Qué hace | Quién puede llamarlo |
|---|---|---|
| `auth.py` | Login, logout y `current_user`, la guardia de las demás rutas | `login` y `logout` abiertos |
| `reference.py` | Municipios y bases (datos de referencia) | Con sesión |
| `vehicles.py` | Inventario de vehículos y qué impide enviarlos | Con sesión |
| `equipment.py` | Material: existencias y movimientos | Con sesión |
| `incidents.py` | Incidentes: crear, verificar, cerrar y reabrir | Con sesión |
| `calls.py` | Recibir y listar llamadas (la agrupación y la IA son otras tareas) | Con sesión; `POST /api/admin/calls/seed` solo admin |
| `admin.py` | Usuarios y registro de auditoría | Solo admin |
| `admin_resources.py` | Bases, vehículos, personal, material y mantenimiento | Solo admin |
| `data_source.py` | Las dos fuentes de datos con los mismos métodos (`CsvSource` y `DbSource`) | Interno |
| `main.py` | Monta las rutas, el CORS y `/health` | `/health` abierto |

Piezas que existen pero no están conectadas a ninguna ruta:

| Archivo | Qué hace | Cómo se usa hoy |
|---|---|---|
| `candidates.py` | Preselecciona los incidentes a los que podría pertenecer una llamada nueva (T41). Función pura | Solo en pruebas |
| `triangulation.py` | Calcula el cruce de rumbos de llamadas del mismo fuego: un punto o una zona (T40). Función pura | Solo en pruebas |
| `evaluation.py` | Mide la agrupación de llamadas contra `data/calls_answers.json` (T44) | `python -m app.evaluation predicted.json` |
| `claude_client.py` | Única puerta de entrada a Claude | Solo `check_claude.py` y pruebas |
| `call_seed.py` | Convierte el guion `data/calls.json` en llamadas de una carga de prueba | Lo usa `calls.py` en `/api/admin/calls/seed` |

Reglas que el código ya cumple:

- La clave de Anthropic solo existe en el backend.
- Las sesiones se guardan en la base de datos: la cookie lleva un token al azar y la tabla solo su SHA-256. Al cerrar sesión o desactivar a un usuario se corta el acceso al momento.
- Un error de validación tiene siempre la misma forma (`detail.code` y `detail.message`), definida en `main.py`.

## 3. Datos

`DATA_SOURCE` elige de dónde lee y escribe el backend. Las dos fuentes exponen los mismos métodos.

| | `CsvSource` (por defecto) | `DbSource` |
|---|---|---|
| Dónde | Ficheros de `data/` | Supabase (PostgreSQL), con `DATABASE_URL` |
| Persistencia | En memoria: se pierde al reiniciar | Permanente |
| Para qué | Desarrollo y pruebas, sin base de datos | Uso real de la simulación |

Tablas del esquema (`backend/migrations/`):

- Geografía de referencia: `municipalities`, `gazetteer`, `bases`.
- Inventario: `vehicles`, `personnel`, `equipment`, `maintenance_records`.
- Operaciones: `incidents`, `calls`, `road_closures`, `assignments`, `public_alerts`.
- Seguridad y trazabilidad: `users`, `sessions`, `audit_log`.

Cada cambio de estado y cada decisión se anotan en `audit_log` con hora, autor y motivo.

## 4. Una petición típica

```mermaid
sequenceDiagram
    participant N as Navegador
    participant A as FastAPI
    participant F as Fuente de datos

    N->>A: POST /api/auth/login (usuario y contraseña)
    A->>F: busca el usuario y crea la sesión (solo guarda el hash del token)
    A-->>N: cookie de sesión
    N->>A: GET /api/municipalities (con la cookie)
    A->>F: current_user: ¿es válida la sesión?
    F-->>A: usuario
    A->>F: list_municipalities()
    F-->>A: filas
    A-->>N: JSON
```

## 5. Despliegue

Definido en `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `k8s/` y `.github/workflows/`. La guía completa está en `k8s/README.md`.

```mermaid
flowchart LR
    internet(["Internet<br/>HTTPS"])

    subgraph cluster["Kubernetes"]
        ingress["Ingress nginx<br/>TLS con cert-manager y Let's Encrypt"]
        front["Frontend<br/>nginx + React (SPA), puerto 80"]
        back["Backend<br/>FastAPI, puerto 8001"]
    end

    supabase[("Supabase PostgreSQL<br/>solo con DATA_SOURCE=db")]

    internet --> ingress
    ingress -->|"/"| front
    ingress -->|"/api/*"| back
    back --> supabase

    subgraph ci["GitHub Actions"]
        build["build-push.yml<br/>al subir a main"]
        deploy["deploy.yml<br/>a mano"]
    end

    harbor[("Harbor<br/>imágenes")]
    build --> harbor
    deploy -->|"despliega la imagen"| cluster
```

- Imágenes: backend sobre `python:3.12-slim`; frontend compilado con `node:22-alpine` y servido con `nginx:alpine`.
- `build-push.yml` se lanza al subir a `main` y sube las imágenes a Harbor. `deploy.yml` se lanza a mano e indica la etiqueta de la imagen (por defecto `latest`).
- `CORS_ORIGINS` (por defecto `http://localhost:5173`) lista los orígenes permitidos; en producción se define con el dominio público.

## Qué no cubre este documento

- Lo que `CLAUDE.md` da por propuesto y aún no existe: Server-Sent Events para la actualización en vivo. El esquema de la base ya usa columnas `geography`, pero no se han comprobado aquí las consultas por distancia.
- Las rutas con su forma exacta de entrada y salida: están en `docs/api-contract.md`.
- El formato del guion de llamadas: está en `docs/calls-format.md`.
