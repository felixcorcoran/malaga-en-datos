# 0005. PostGIS desde el principio

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

La sección «Cerca de ti» necesitará consultas geográficas (lo que hay en un radio, lo más cercano). En la fase 1 las coordenadas se guardan como números.

## Decisión

Usar la imagen `postgis/postgis` en Docker Compose y en CI desde ya, aunque la fase 1 no use la extensión. Neon incluye PostGIS.

## Consecuencias

- Cuando llegue GeoDjango no hará falta cambiar de imagen ni de base de datos.
- Las columnas de latitud y longitud se podrán convertir a `PointField` con una migración.

Actualización (08/12/2026): «Cerca de ti» no usa PostGIS ni GeoDjango por ahora, porque Vercel no tiene GDAL y con unos miles de puntos no hace falta. Ver [0008](0008-cerca-de-ti-sin-geodjango.md).
