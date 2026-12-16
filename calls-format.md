# Formato del guion de llamadas simuladas

Todos los datos son ficticios. La geografía es la real del Jiloca.

- `data/calls.json`: lo que recibe el sistema.
- `data/calls_answers.json`: la respuesta correcta. **Nunca se envía a la IA**: se usa para medir la agrupación.

## `calls.json`

Lista `calls`. Cada llamada tiene:

| Campo | Regla |
| --- | --- |
| `id` | `C01` a `C20`, sin repetir |
| `time` | `HH:MM:SS`, en orden creciente |
| `caller_lat`, `caller_lon` | Posición de quien llama, copiada de `data/gazetteer.csv` |
| `text` | En español, como hablaría un vecino. Puede no indicar dirección |

La dirección en la que mira quien llama va solo en el texto: extraerla es trabajo de la IA.

## `calls_answers.json`

Lista `incidents`, con los focos reales (su posición es inventada):

| Campo | Regla |
| --- | --- |
| `id` | `F1`, `F2`, `F3` |
| `lat`, `lon` | Posición real del foco simulado |
| `note` | Descripción corta en inglés |

Lista `answers`, con una respuesta por llamada:

| Campo | Regla |
| --- | --- |
| `call_id` | El `id` de la llamada |
| `type` | `fire` o `road_closure` |
| `incident_id` | Solo si `type` es `fire`: el foco real |
| `is_real` | Solo si `type` es `road_closure`: `false` si es un rumor falso |
