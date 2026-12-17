# Pruebas del backend

Estado a 17 de diciembre de 2026: **261 pruebas pasan** al unir `main` con `feat/call-extraction`. La rama de T38 sola tiene menos, porque va por detrás de `main`.

## Cómo ejecutarlas

Desde `backend/` (PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pytest                                  # todas
.\.venv\Scripts\python.exe -m pytest tests/test_call_extraction.py    # un fichero
.\.venv\Scripts\python.exe -m pytest -k audit                         # las que contengan ese texto en el nombre
.\.venv\Scripts\python.exe -m pytest -v                               # con el nombre de cada prueba
```

No necesitan base de datos, clave de Anthropic ni red: usan datos en memoria (`CsvSource`) y, para Claude, un cliente falso.

## Qué cubre cada fichero

| Fichero en `backend/tests/` | Pruebas | Qué comprueba |
| --- | --- | --- |
| `test_health.py` | 1 | El servidor responde |
| `test_auth.py` | 23 | Inicio y cierre de sesión, caducidad y bloqueo tras cinco fallos |
| `test_admin.py` | 20 | Gestión de usuarios y permisos de administrador |
| `test_admin_resources.py` | 26 | Alta, edición y retirada de bases y vehículos |
| `test_admin_personnel.py` | 15 | Gestión de personal y dotaciones |
| `test_admin_equipment.py` | 15 | Gestión de material |
| `test_admin_maintenance.py` | 15 | Partes de avería e ITV y bloqueo de vehículos |
| `test_vehicles.py` | 17 | Listado, estados y dotación mínima |
| `test_equipment.py` | 16 | Entradas y salidas de material |
| `test_audit.py` | 8 | Registro de cambios (`audit_log`) |
| `test_reference.py` | 2 | Municipios y bases |
| `test_incidents.py` | 15 | Crear, verificar, cerrar y reabrir focos |
| `test_calls.py` | 20 | Recibir y listar llamadas |
| `test_call_seed.py` | 7 | Carga de las 20 llamadas de prueba |
| `test_call_extraction.py` | 10 | Extracción de datos de una llamada (T38) |
| `test_claude_client.py` | 2 | Conexión con Claude y aviso si falta la clave |
| `test_candidates.py` | 13 | Preselección de focos (T41) |
| `test_triangulation.py` | 14 | Cruce de rumbos (T40) |
| `test_evaluation.py` | 17 | Medida de la agrupación (T44) |
| `test_load_inventory.py` | 5 | CSV de material y mantenimiento y su carga |

## Pruebas de la extracción (T38)

Usan `FakeClient`, que sustituye a Claude y devuelve una respuesta preparada. Comprueban el código que rodea a Claude, no lo que Claude responde.

- Cada punto cardinal se convierte en sus grados.
- El texto de la llamada viaja como dato, sin herramientas, también si intenta dar órdenes.
- Un lugar que no está en el texto se descarta.
- Una respuesta vacía o incompleta lanza `ExtractionError`.
- El formato rechaza valores fuera de las listas.

## Comprobación con Claude real

No forma parte de `pytest`: usa la clave de `.env` y gasta saldo de la API.

```powershell
.\.venv\Scripts\python.exe -m app.check_extraction
```

Procesa las 20 llamadas de `data/calls.json`. "Válidas: 20/20" significa que las respuestas tienen el formato esperado, no que sean correctas: hay que revisar las filas.

## Lo que no está cubierto

- El frontend no tiene pruebas; solo se comprueba con `npm run build` y `npm run lint`.
- La base de datos real (`DbSource`) no se prueba con estas pruebas en memoria.
- No hay prueba de que un nombre dentro de otro (Báguena en Burbáguena) se rechace, aunque el código ya lo hace.
- Una respuesta de Claude cortada o negativa lanza `ValidationError` en lugar de `ExtractionError`.
- En la llamada C10, Claude no identifica dónde está quien llama.
