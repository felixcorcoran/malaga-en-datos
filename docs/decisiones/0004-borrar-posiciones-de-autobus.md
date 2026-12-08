# 0004. Las posiciones de autobús en bruto se borran a los 30 días

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Cada recogida trae entre 100 y 200 posiciones de autobús: decenas de miles de filas al día. El plan gratuito de Neon da 0,5 GB.

## Decisión

Guardar las posiciones en bruto 30 días (`BUS_POSITIONS_KEEP_DAYS`) y borrarlas después, en la misma recogida (`collect --prune`) o con la tarea diaria de Celery. Las lecturas de aparcamientos, mucho más pequeñas, se guardan siempre.

Antes de borrar nada, cada hora terminada se resume en `BusLineHour`: cuántos autobuses distintos de cada línea circularon en esa hora y en cuántas recogidas apareció la línea. El resumen se guarda para siempre (unas 50 líneas × 24 horas ≈ 1.200 filas al día).

## Consecuencias

- La base de datos se mantiene muy por debajo del límite.
- Más allá de 30 días solo se puede saber cuántos autobuses circularon por línea y hora, no por dónde.
- El resumen rehace la última hora ya resumida en cada recogida, por si llegaron posiciones tarde.
