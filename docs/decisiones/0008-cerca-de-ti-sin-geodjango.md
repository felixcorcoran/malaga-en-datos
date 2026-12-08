# 0008. «Cerca de ti» sin GeoDjango: caja de coordenadas y distancia exacta

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

«Cerca de ti» busca lo que hay a menos de 800 m de un punto en cinco capas del Ayuntamiento: paradas de la EMT (≈1.100), desfibriladores (≈500), aparcamientos de bici (≈230), paradas de taxi (≈100) y wifi municipal (≈90). En total, unos 2.000 puntos que cambian poco.

GeoDjango necesita las librerías GDAL y GEOS instaladas en el servidor. Vercel ([0007](0007-web-en-vercel.md)) no las trae y no se pueden instalar en sus funciones.

## Decisión

Guardar latitud y longitud como números, con un índice sobre ambas. Para buscar: filtrar en la base de datos por una caja de ±800 m alrededor del punto, y calcular en Python la distancia exacta (haversine) de los pocos puntos que caen dentro.

Las capas se importan con `manage.py import_places` una vez a la semana (flujo `places.yml`). Una capa que no se descarga o llega vacía se deja como estaba: un mal día del portal no vacía el mapa.

## Consecuencias

- Funciona en cualquier Postgres y en cualquier alojamiento, sin librerías de sistema.
- Con miles de puntos la consulta tarda milisegundos. Si algún día fueran cientos de miles, o hicieran falta polígonos (barrios, distritos), habría que pasar a PostGIS con consultas propias o a GeoDjango en un alojamiento que tenga GDAL.
- La base de datos sigue teniendo PostGIS disponible ([0005](0005-postgis-desde-el-principio.md)) para cuando haga falta.
- No se guardan los correos ni teléfonos de contacto que traen algunos ficheros: no hacen falta y son de personas.
- La ubicación de quien busca solo viaja en la URL de esa petición, redondeada a unos 10 m, y no se guarda.
