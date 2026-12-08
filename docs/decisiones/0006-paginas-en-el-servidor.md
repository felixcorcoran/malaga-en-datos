# 0006. Páginas hechas en el servidor, gráficas en SVG y Leaflet sin CDN

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Las páginas de «Moverse» muestran unas pocas cifras, una lista, un mapa y una gráfica del día. Las ve gente desde el móvil, a menudo con mala cobertura. El proyecto también tiene que enseñar Django tal como se usa en muchas empresas.

## Decisión

- Plantillas de Django, sin framework de JavaScript.
- Las gráficas se dibujan en el servidor como SVG (`movilidad/charts.py`): no hace falta librería de gráficas y se ven aunque falle el JavaScript.
- Los mapas usan Leaflet 1.9.4, copiado en `static/vendor/leaflet/` con su licencia, y teselas de OpenStreetMap. El único JavaScript propio es `static/js/map.js`.
- Los ficheros estáticos los sirve la propia app con WhiteNoise.
- Las horas se agrupan en hora de Madrid; en la base de datos todo está en UTC.

## Consecuencias

- Páginas ligeras y rápidas; el mapa es la única parte que necesita JavaScript.
- No se depende de un CDN de terceros para el código.
- Las teselas de OpenStreetMap tienen una política de uso razonable. Si el tráfico creciera mucho habría que pasar a otro proveedor de teselas.
- Si algún día hace falta interacción rica (filtrar por fechas, comparar aparcamientos), se puede añadir con htmx o con una isla de JavaScript sin rehacer las páginas.
