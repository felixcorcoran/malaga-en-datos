# 0002. Guardar la historia nosotros, desde el primer día

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

El portal publica solo el estado actual de aparcamientos y autobuses y lo sobrescribe. No hay histórico descargable. Las gráficas útiles (ocupación por hora y día de la semana) necesitan semanas de datos.

## Decisión

Empezar la recogida antes que cualquier página, con lecturas idempotentes (únicas por la hora de publicación) y un registro de cada intento (`CollectionRun`).

## Consecuencias

- Cuando lleguen las gráficas ya habrá semanas de datos.
- Los huecos (caídas del portal, ejecuciones que no llegaron) quedan registrados y se pueden mostrar en lugar de esconderlos.
- La hora de cada lectura es la del Ayuntamiento, no la de nuestra recogida: si el fichero no cambia, no se guarda otra vez.
