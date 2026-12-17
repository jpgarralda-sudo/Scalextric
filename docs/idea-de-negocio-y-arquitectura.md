# Scalextric: idea de negocio y arquitectura

> Foto del proyecto el 17 de diciembre de 2026 por la mañana. No recoge los cambios posteriores (focos, datos de inventario, llamadas, extracción).

## Resumen

Scalextric es una web de simulación para un centro de emergencias de la comarca del Jiloca (Teruel), con 40 municipios rodeados de monte. Reúne en un solo sitio los recursos del centro y lo que pasa sobre el terreno, para **decidir rápido y poder explicar por qué**.

Presentamos un primer prototipo funcional en un hackatón (Reto 8, emergencias e incendios forestales), entre cuatro personas.

- **Qué hace:** inventario de medios, mapa único, agrupación de llamadas y cola de prioridad explicada.
- **Papel de la IA:** propone; una persona decide. No confirma focos, no envía medios ni publica avisos.
- **Límites:** es una simulación y se ve en pantalla; nada militar y ningún dato personal real.
- **Estado a 17 de diciembre:** funcionan el acceso, la administración, el inventario de vehículos y el mapa base. La agrupación de llamadas y la prioridad están por construir.

## El problema

Hoy los avisos llegan por teléfono, los medios se coordinan por radio y cada área usa un mapa distinto. De ahí salen cinco problemas.

| Problema | Consecuencia | Objetivo mínimo |
| --- | --- | --- |
| Varias llamadas por el mismo incendio | Parece que hay más fuegos de los que hay | Saber cuántos incendios hay de verdad |
| Rumores mezclados con datos confirmados | Se puede actuar sobre algo falso | Que nadie tome un rumor por cierto |
| No se sabe qué medios están libres | Se pierde tiempo preguntando por radio | Saberlo al momento |
| Cuesta decidir qué atender primero | Se decide tarde y es difícil justificarlo | Ordenar los focos con motivos visibles |
| Los vecinos no saben qué hacer | Circulan rumores y hay riesgo evitable | Avisos claros y aprobados por una persona |

Hay además una dificultad propia del incendio forestal: quien llama no está en el fuego, sino que ve el humo desde lejos. Por eso hay que guardar dónde está y hacia dónde mira.

## La propuesta

Dos apartados que comparten la misma base de datos: **Inventario** y **Mapa**. Si un camión sale, deja de figurar como libre para todos.

| Solución | Problema que cubre | Estado |
| --- | --- | --- |
| Inventario con estados, mantenimiento e ITV | Medios libres | Vehículos hechos; resto en administración |
| Agrupación de llamadas en focos | Llamadas repetidas | Pendiente |
| Estado *sin comprobar*, *confirmado* o *descartado*, con su fuente | Rumores | Regla en la base de datos; falta la pantalla |
| Cola de prioridad con factores a la vista | Qué atender primero | Pendiente |
| Página de avisos por municipio | Vecinos | Pendiente y aún por confirmar |

El valor para quien coordina está en tres cosas:

- **Una sola imagen de la situación**, en lugar de teléfono, radio y varios mapas.
- **Decisiones que se pueden explicar**, porque cada cambio queda con hora, autor y motivo.
- **Prudencia por diseño:** nada se confirma ni se publica sin una persona.

Queda fuera de la primera versión: conexión con el 112 o sistemas reales, datos personales reales, predicción de la propagación y cálculo de rutas.

## Idea de negocio

Nos dirigimos a **servicios de emergencias y servicios públicos**. La forma de ingresos y el precio siguen siendo una propuesta por debatir.

### Posicionamiento propuesto

Una herramienta de **entrenamiento y simulacros a escala comarcal**, no un sustituto de los sistemas oficiales. Aragón ya tiene un [centro 112](https://www.aragon.es/-/centro-de-emergencias-112-de-aragon) y en 2026 anunció una [plataforma de incendios forestales integrada con él](https://www.elespanol.com/aragon/actualidad/20260316/aragon-moderniza-gestion-incendios-forestales-plataforma-global-toda-informacion-clave-clic/1003744171165_0.html). También hay productos comerciales con modo de formación, como [iSafety de Indra](https://www.indracompany.com/sites/default/files/indra_isafety_sistema_integral_gestion_emergencias_b.pdf). Competir ahí no es realista para un prototipo.

Nuestro hueco posible: ensayar la coordinación con la geografía real de una comarca, casos ficticios y una IA cuyo razonamiento se ve.

### A quién nos dirigimos

| Cliente | Qué le aporta | Qué hay que comprobar |
| --- | --- | --- |
| Servicios de emergencias, como centros de coordinación, protección civil o bomberos | Entrenar a quien atiende y prioriza, y repasar después cada decisión con el registro | Cómo ensayan hoy y si usarían una herramienta externa |
| Servicios públicos, como comarcas, ayuntamientos o responsables de carreteras | Ensayar la coordinación entre áreas sobre un solo mapa, con cortes y avisos a vecinos | Quién organiza los simulacros y quién los paga |

Vender para **uso en emergencias reales** sería otro producto: exigiría datos reales con protección de datos, conexión con el 112 y disponibilidad permanente. La primera versión se ofrece solo como simulación.

### Formas de ingresos posibles

| Modelo | A favor | En contra |
| --- | --- | --- |
| Suscripción anual por comarca | Ingreso estable y mantenimiento incluido | La compra pública es lenta |
| Servicio de simulacros preparados | Se cobra por un resultado concreto | Depende de las horas del equipo |
| Código abierto y cobrar la adaptación | Facilita probarlo y genera confianza | Ingresos irregulares |

Para empezar encaja mejor el **servicio de simulacros**: permite validar con pocos usuarios antes de montar una suscripción. Al ser clientes sobre todo públicos, hay que contar con los plazos de la contratación pública.

### Costes a tener en cuenta

Alojamiento de la web y del servidor, base de datos en Supabase, uso de la API de Claude (crece con el número de llamadas simuladas) y horas para adaptar los datos de cada comarca. No hay cifras estimadas todavía.

Antes de vender habría que confirmar las licencias de los datos, varias aún pendientes.

## Arquitectura

```mermaid
flowchart LR
  W[Web React + Leaflet] <-->|API y eventos| S[Servidor FastAPI: reglas y prioridad]
  S --> D[(Supabase PostgreSQL + PostGIS)]
  S --> A[API de Claude]
```

| Capa | Elección | Por qué |
| --- | --- | --- |
| Web | React con Vite y TypeScript | Es un panel interno y no necesita renderizado en servidor |
| Mapa | Leaflet con teselas del IGN | Sencillo para puntos, zonas y líneas; cartografía oficial sin clave, con atribución |
| Servidor | FastAPI | Valida las entradas y permite probar la lógica en Python |
| Datos | PostgreSQL con PostGIS en Supabase | Permite consultar por distancia y trabajar los cuatro sobre la misma base |
| IA | SDK oficial de Anthropic | La clave nunca sale del servidor |
| Actualización en vivo | Server-Sent Events (previsto) | Basta con enviar del servidor a la pantalla |
| Despliegue | Vercel y Render o Railway (previsto) | Encaja con la web y el servidor separados |

La separación tiene un coste: son dos despliegues. Se descartó hacerlo todo en Next.js porque la parte de IA quedaría fuera de Python, y SQLite en local porque dificulta trabajar varios a la vez y publicar.

## El papel de la IA

```mermaid
flowchart LR
  L[Llamada] --> E[Claude extrae los datos]
  E --> C[El código preselecciona focos]
  C --> P[Claude propone agrupación y motivo]
  P --> H[Una persona decide]
```

La IA se usa donde hay lenguaje libre: entender el relato, comparar descripciones, explicar en una frase y redactar avisos. Lo que debe dar siempre el mismo resultado (inventario, distancias, prioridad) lo calcula código con reglas visibles.

Si la IA falla o tarda, las llamadas siguen entrando como puntos sin agrupar y el operador puede agruparlas a mano.

### Cómo sabremos si funciona

Con 20 llamadas simuladas sobre 3 focos de respuesta conocida se cuentan dos errores: unir dos incendios distintos y partir uno en varios. El primero es el más grave, porque oculta un fuego. Las respuestas correctas nunca se envían a la IA.

## Plan, riesgos y decisiones pendientes

| Hito | Qué demuestra | Situación |
| --- | --- | --- |
| 1. Arranque | El equipo trabaja sobre la misma base | Cumplido |
| 2. Datos y contratos | Una base vacía se carga con un comando | Falta compartir la carga y el material |
| 3. APIs base | Las API responden y la web está publicada | Empezado |
| 4. Inventario y mapa | Se usa sin IA | Avanzado en inventario |
| 5. Agrupación | 20 llamadas acaban en los focos reales | Apenas iniciado |
| 6. Prioridad y demo | Guion completo ensayado | Sin empezar |

El detalle está en el [informe de avance](informe-avance-2026-12-17.md) y en la [documentación técnica](documentacion-tecnica.md).

### Riesgos principales

- **La parte diferencial es la que falta.** La agrupación y la prioridad deberían adelantarse a las pantallas secundarias.
- **Claude no se ha probado** con una clave real.
- **Confundir la simulación con un aviso real.** El rótulo permanece visible, también en la futura página pública.

### Por decidir entre los cuatro

- Plazo y formato de la entrega.
- Llamadas como texto o como audio; se propone texto primero.
- Si se incluye la página de avisos a vecinos.
- Modelo de ingresos y precio.

### Siguiente paso de negocio

Hablar con una persona de un servicio de emergencias y otra de un servicio público, y preguntarles cómo ensayan hoy. Sin esas conversaciones, la idea de negocio es una hipótesis.
