# 0004. Las posiciones de autobús en bruto se borran a los 30 días

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Cada recogida trae entre 100 y 200 posiciones de autobús: decenas de miles de filas al día. El plan gratuito de Neon da 0,5 GB.

## Decisión

Guardar las posiciones en bruto 30 días (`BUS_POSITIONS_KEEP_DAYS`) y borrarlas después, en la misma recogida (`collect --prune`) o con la tarea diaria de Celery. Las lecturas de aparcamientos, mucho más pequeñas, se guardan siempre.

## Consecuencias

- La base de datos se mantiene muy por debajo del límite.
- Para mirar más atrás de 30 días hará falta guardar antes agregados (autobuses por línea y hora). Se hará en la fase de la sección «Moverse».
