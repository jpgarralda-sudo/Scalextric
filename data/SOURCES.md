# Fuentes de `data/`

| Fichero | Contenido | Fuente | Licencia y atribución |
|---|---|---|---|
| `municipalities.csv` | 40 municipios (punto del casco urbano) | IAEST, Nomenclátor de Aragón por comarcas 2025, hoja 25 (`nomenclator_comarcas2025.xlsx`) + geocodificador CartoCiudad (IGN) | IAEST: pendiente de confirmar. CartoCiudad: pendiente de confirmar |
| `gazetteer.csv` (`municipality`, `locality`) | 58 entidades singulares de población | Igual que la fila anterior | Igual que la fila anterior |
| `gazetteer.csv` (`place`, `hermitage`) | 1.319 parajes y 81 ermitas | Nomenclátor Geográfico Básico de España (NGBE), IGN, vía `api-features.ign.es/collections/namedplace` | CC BY 4.0, «CC BY 4.0 ign.es» (declarado en el servicio WFS del NGBE) |
| `roads.geojson` | 51 carreteras con matrícula, recortadas a la comarca | IGR Redes de Transporte (IGR-RT) 2026, CNIG, provincia de Teruel, `red_viaria.gpkg` | Licencia compatible con CC BY 4.0 (Orden FOM/2807/2015). Atribución: «IGR-RT 2026 CC-BY 4.0 scne.es». Pendiente: la fórmula para obras derivadas, porque el fichero está recortado y simplificado |
| `bases.csv` | 3 bases reales, con posición aproximada | Directorio de la DPT, noticia sobre la base INFOAR, CartoCiudad y `gazetteer.csv` | Atribución y licencia: pendiente de confirmar |
| `vehicles.csv` | 12 vehículos con indicativo ficticio `SIM-` | Tipos por parque: BOP de Teruel n.º 82, 6 de mayo de 2025. Cisterna y helicóptero: ver columna `source` | Datos sueltos citados. `min_crew` y casi toda el agua son inventados (ver `notes`) |
| `personnel.csv` | 15 personas ficticias | Inventado. Solo el número de personas de guardia por base sigue las fuentes anteriores | No aplica |
| `risk_factors.csv` | 58 núcleos: población y mayores de 65 (reales); viviendas y personas en riesgo (simuladas) | IAEST, Nomenclátor de Aragón por comarcas 2025, hoja 25 + `gazetteer.csv`. Viviendas: población / 2,5. En riesgo: mayores de 65 | IAEST: pendiente de confirmar |
| `wind.json` | Un viento del este a 25 km/h para todo el escenario | Inventado | No aplica |

Cada fila o elemento lleva su propia fuente (`source`) y la fecha de consulta (`retrieved_at`).

## Criterios

- **Parajes**: lugares del NGBE de tipo «Paraje». **Ermitas**: el NGBE no tiene un tipo «ermita», así que se toman los lugares cuyo nombre empieza por «Ermita» o «Santuario».
- Cada lugar se asigna al municipio cuyo polígono (CartoCiudad) lo contiene. Los que no caen en ningún municipio de la comarca se descartan.
- **Alias** (`aliases`): vacíos. Las fuentes oficiales consultadas no dan nombres alternativos para estos tipos.
- Los nombres repiten (por ejemplo, «La Dehesa» aparece 13 veces). La clave única es `ine_code` (poblaciones) o `ngbe_id` (NGBE).
- **Carreteras**: tramos de clase «Carretera convencional» o «Autopista libre / autovía», en servicio, de un vial con matrícula (A-23, N-234, TE-V-1521...). `road_type` sale de la clase o del titular con más longitud en la provincia, sin contar los tramos compartidos con otra carretera.
- Quedan fuera de `roads.geojson`: unos 80 km de tramos sin nombre ni titular («Desconocido»), los caminos y la vía verde con clase de carretera, los tramos fuera de servicio o en construcción, y el vial europeo «Red TEN-T», que duplica la A-23. `name` solo tiene valor cuando la fuente da un nombre (A-23 «Autovía Mudéjar», N-211A); en las demás es `null`.
- Geometría simplificada con una tolerancia de unos 2 m y 6 decimales: 178 KB (599 KB sin simplificar).

## Cómo regenerar

Desde la carpeta `Scalextric`:

1. `python data/build_gazetteer.py`: genera `municipalities.csv` y `gazetteer.csv`. Solo usa la librería estándar. Guarda las respuestas en `data/.cartociudad_cache.json` (ignorado por git). Si borras la caché, vuelve a consultar los servicios.
2. Carreteras, solo la primera vez:
   1. Descarga del CNIG (https://centrodedescargas.cnig.es/CentroDescargas/redes-transporte), con Provincia TERUEL y formato GeoPackage, el fichero `RT_TERUEL_gpkg.zip`.
   2. Extrae `red_viaria.gpkg` en `data/raw/RT_TERUEL/` (la carpeta `data/raw/` está ignorada por git).
   3. Crea el entorno con shapely: `python -m venv data/.venv` y después `data/.venv/Scripts/python -m pip install -r data/requirements.txt`.
3. `data/.venv/Scripts/python data/build_roads.py`: genera `roads.geojson`. Usa los polígonos de la caché del paso 1 y los descarga si faltan.

Los dos scripts comprueban, antes de terminar, que no haya duplicados, que cada punto caiga dentro de su municipio y que el GeoJSON sea válido y quede dentro de la comarca.
