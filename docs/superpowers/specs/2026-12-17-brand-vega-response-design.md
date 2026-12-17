# Imagen de marca: Vega Response

## Por qué

La web funcionaba, pero se veía genérica. El equipo quiere una identidad propia para la demo, sin
perder legibilidad en las pantallas donde se decide.

## Decisiones

- Nombre: **Vega Response**. Descriptor: «Centro de emergencias del Jiloca. Simulación».
- Logotipo: dos cauces en V y un punto naranja donde se localiza el aviso (`Logo.tsx`).
- Tipografía: Bricolage Grotesque en títulos y Figtree en texto (Google Fonts, con la del sistema de reserva).
- Tema claro y oscuro; se recuerda en el navegador y por defecto sigue al sistema.
- Login: mapa dibujado de la comarca a pantalla completa. Solo geografía: se ve antes de identificarse.
- Inicio (`/`): paisaje dibujado en código y resumen con datos reales de la API.
- Mapa, Inventario y Administración: mismos colores y tipografía, sin paisaje.
- El rojo y el naranja quedan para incidentes y alertas; el amarillo, para el rótulo y el foco del teclado.

## Alternativas descartadas

- Mapa a pantalla completa en todas las pantallas: se lee peor sobre las teselas y obligaba a rehacer el mapa.
- Sala de control densa y oscura: se quedaba lejos del estilo buscado.

## Notas técnicas

- Los estilos de marca están en `frontend/src/brand.css`, cargado después de `index.css`.
- `frontend/src/data/townPoints.ts` copia `data/municipalities.csv`: el login no puede pedirlo a la API.
  Si cambia el CSV, hay que actualizarlo.
- La línea del valle en el login une pueblos; no es el cauce real del Jiloca.
- La tarjeta de personal del boceto se cambió por «Vehículos desplegados»: un operador no puede leer el
  personal con la API actual.
