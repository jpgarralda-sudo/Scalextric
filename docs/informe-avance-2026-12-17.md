# Scalextric: informe de avance

> Foto del proyecto el 17 de diciembre de 2026 por la mañana. No recoge los cambios posteriores (focos, datos de inventario, llamadas, extracción).

## Resumen

El primer hito está cumplido y el segundo está a falta de datos y de compartir el script de carga. De las 55 tareas, 19 están hechas, 8 tienen una parte hecha y 28 están pendientes.

La web ya tiene inicio de sesión, gestión de recursos, vehículos guardados en la base de datos y registro de cambios. Todavía no hay llamadas, focos, cortes de carretera ni ninguna función de IA en pantalla.

El recuento sale de la rama `main` del repositorio, con los cambios fechados hasta el 16 de diciembre a las 20:07, no de la hoja de reparto.

## Avance por hitos

Los hitos y sus criterios de cierre son los de la [pizarra de flujo de trabajo](https://claude.ai/artifact/UrDoz4iZAJRXfpwxSpoqAT). Agrupan por dependencias, no por fechas.

| Hito | Criterio de cierre | Hechas | Parciales | Pendientes | Situación |
| --- | --- | --- | --- | --- | --- |
| 1. Arranque | Los cuatro conectan y hay pantallas vacías | 5 de 5 | 0 | 0 | Cumplido |
| 2. Datos y contratos | Una base vacía se carga con un comando | 5 de 8 | 2 | 1 | Falta compartir la carga |
| 3. APIs base | Las API responden y la web está publicada | 3 de 10 | 3 | 4 | Empezado |
| 4. Inventario y mapa | Se usa sin IA | 6 de 14 | 2 | 6 | Avanzado en inventario |
| 5. Agrupación | 20 llamadas acaban en los focos reales | 0 de 10 | 1 | 9 | Apenas iniciado |
| 6. Prioridad y demo | Guion completo ensayado | 0 de 8 | 0 | 8 | Sin empezar |

Detalle de lo hecho y lo parcial:

| Hito | Hechas | Parciales |
| --- | --- | --- |
| 1 | T01, T02, T03, T04, T07 | Ninguna |
| 2 | T05, T08, T09, T11, T12 | T06: contrato en borrador, sin sesión ni gestión. T13: script de carga fuera del repositorio |
| 3 | T14, T17, T45 | T15: personal sin cambio de estado. T16: material sin entradas ni salidas. T37: Claude sin probar |
| 4 | T18, T19, T20, T21, T24, T25 | T22: falta ver horas de servicio. T23: faltan entradas y salidas |
| 5 | Ninguna | T35: envío desde Inventario, todavía no desde el mapa |

## Lo implementado

Sobre `main` pasan las 144 pruebas del servidor y la web compila sin errores. El detalle está en la [documentación técnica](documentacion-tecnica.md).

- Acceso con usuario y contraseña, con bloqueo tras cinco intentos fallidos.
- Inventario de vehículos: dotación, estado, filtro de libres y envío a un municipio.
- Reglas en el servidor: no sale un vehículo con avería abierta, ITV caducada o dotación incompleta.
- Administración de usuarios, bases, vehículos, personal, material y mantenimiento.
- Registro de cambios con autor, hora y motivo opcional.
- Mapa del Jiloca con los 40 municipios, las bases y la cartografía del IGN.
- Base de datos en cinco migraciones, con protección por filas.
- Datos de partida: 1458 lugares, 51 carreteras, 3 bases, 12 vehículos, 15 personas, 20 llamadas y factores de riesgo.

## Pendiente y riesgos


| Riesgo | Por qué importa | Qué hacer |
| --- | --- | --- |
| El script de carga solo existe en local | El equipo no puede cargar una base vacía (hito 2) | Decidir si vuelve al repositorio |
| No existe el material ni el mantenimiento de partida (T10) | Los apartados arrancan vacíos en la demo | Crearlos y añadirlos a la carga |
| El contrato de la API no refleja lo construido | Las nuevas API pueden no encajar | Actualizarlo y aceptarlo los cuatro |
| Claude sin probar con clave real | Toda la parte de IA depende de esa conexión | Conseguir la clave y probar |
| Sin constancia de despliegue (T52, T53) | El hito 3 exige la web publicada | Desplegar una primera versión |

Sin decidir: plazo y formato de entrega.

## Siguientes pasos

1. Recuperar el script de carga en el repositorio (T13, Jorge y Danny).
2. Crear el material y el mantenimiento de partida (T10, Víctor).
3. Actualizar y aceptar el contrato de la API (T06, los cuatro).
4. Crear las API de llamadas, focos y cortes (T26, T30, T33, Víctor).

Tareas de Víctor: 3 hechas (T02, T05 y T19), 2 parciales (T15 y T37) y 8 pendientes (T10, T26, T30, T33, T38, T42, T48 y T49). T19 y la parte hecha de T15 las ha implementado Jorge: conviene coordinarse para no repetirlas.

La [hoja de reparto](https://claude.ai/artifact/4i4AXcPhoueYgzrFbUSyHE) no refleja todavía buena parte de este avance.
