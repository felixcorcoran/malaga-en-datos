# 0020. Mapa base vectorial y etiquetas con las plazas

Estado: Aceptada. Fecha: 09/12/2026. Cambia en parte la [0006](0006-paginas-en-el-servidor.md).

## Contexto

Los mapas usaban las teselas estándar de OpenStreetMap: imágenes de 256 px que en pantallas de alta densidad (casi todos los móviles) se ven borrosas, y con mucho detalle (relieve, alturas, rutas de barco) que compite con los datos. En el mapa de aparcamientos, además, cada uno era una chincheta azul igual a las demás: para saber cuántas plazas quedaban había que pulsarla, y las del centro se tapaban entre sí.

CARTO, el fondo claro habitual, ya pide clave de API: sin ella sirve una tesela con una marca de agua.

## Decisión

- Fondo vectorial de [OpenFreeMap](https://openfreemap.org) (gratis, sin clave ni límites), estilo `positron` o `dark` según el modo del sistema, pintado con MapLibre GL 4.7.1 dentro de Leaflet con `@maplibre/maplibre-gl-leaflet` 0.1.4. Los dos están copiados en `static/vendor/maplibre/` con sus licencias, como Leaflet. Si el navegador no tiene WebGL, `map.js` vuelve a las teselas de OpenStreetMap.
- En el mapa de aparcamientos, cada uno es una etiqueta con sus plazas libres, de color según cuántas quedan: 50 o más, de 6 a 49, y 5 o menos (`movilidad/views.py`, `space_level`). Los datos abiertos no dan la capacidad, así que son cifras absolutas.
- Las etiquetas que se tocan se separan lo justo, y cada una queda unida a un punto en su sitio real.
- Pasar por una fila de la lista resalta su etiqueta, y al revés.

## Consecuencias

- Mapas nítidos en cualquier pantalla y con modo oscuro, sin coste.
- Unos 800 kB más de JavaScript (unos 220 kB comprimido) en las páginas con mapa, y solo en ellas.
- Si OpenFreeMap dejara de servir, bastaría con cambiar la dirección del estilo en `map.js`; sin WebGL ya se usa OpenStreetMap.
