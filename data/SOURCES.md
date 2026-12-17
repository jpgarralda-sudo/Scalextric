# Fuentes de `data/`

| Fichero | Contenido | Fuente | Licencia y atribución |
|---|---|---|---|
| `municipalities.csv` | 40 municipios (punto del casco urbano) | IAEST, Nomenclátor de Aragón por comarcas 2025, hoja 25 + geocodificador CartoCiudad (IGN) | IAEST: pendiente de confirmar. CartoCiudad: pendiente de confirmar |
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

## Material y mantenimiento (`equipment.csv`, `maintenance.csv`)

Datos **inventados** para la simulación (tarea T10): no salen de ninguna fuente real.

- `equipment.csv`: 14 materiales repartidos entre las 3 bases de `bases.csv`. Tipos, cantidades, mínimos y fechas de revisión son ficticios.
- `maintenance.csv`: 10 partes de los vehículos de `vehicles.csv`, buscados por indicativo. Averías, fechas de ITV y notas son ficticias. A propósito, SIM-CA-BFP tiene una avería abierta y SIM-TE-VIR la ITV caducada, para que la simulación tenga vehículos bloqueados.
- Los campos vacíos se guardan como NULL. Las fechas de apertura y cierre se guardan a las 00:00, hora de Madrid.
- Se cargan con `backend/load_inventory.py`, que solo inserta lo que falta.
