# 0003. En producción, la recogida corre en GitHub Actions

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

El proyecto tiene que costar cero y sin tarjeta. Un worker y un beat de Celery encendidos todo el día necesitan un servidor siempre activo, y los planes gratuitos que no piden tarjeta duermen los procesos.

## Decisión

En producción, un flujo de GitHub Actions programado cada 5 minutos ejecuta `manage.py migrate` y `manage.py collect --prune` contra Neon (Postgres gratuito). Celery se queda para el entorno local con Docker.

## Consecuencias

- Coste cero mientras el repositorio sea público (los minutos de Actions son ilimitados en repositorios públicos).
- GitHub puede retrasar o saltarse ejecuciones programadas cuando tiene carga. Se acepta: la tabla `CollectionRun` muestra los huecos y las gráficas agregan por hora.
- GitHub desactiva los flujos programados tras 60 días sin actividad en el repositorio. Hay que hacer algún commit de vez en cuando.
- El flujo solo corre si la variable `COLLECT_ENABLED` vale `true`, así que una copia del repositorio no intenta recoger sin base de datos.

## Alternativas descartadas

- **Celery en un servidor gratuito**: los que no piden tarjeta duermen los procesos.
- **Cloud Scheduler o Cloud Run**: piden tarjeta.
