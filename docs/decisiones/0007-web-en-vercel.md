# 0007. La web se publica en Vercel

Estado: Propuesta (pendiente de crear el proyecto en Vercel). Fecha: 08/12/2026.

## Contexto

La web tiene que costar cero y sin tarjeta ([0003](0003-recogida-en-github-actions.md)). Los alojamientos gratuitos para un servidor Python encendido lo duermen cuando no hay visitas y tardan decenas de segundos en despertar. La recogida ya no depende de la web: corre en GitHub Actions.

## Decisión

Publicar la app de Django en Vercel (plan Hobby). Vercel detecta Django por `manage.py`, usa `WSGI_APPLICATION` como punto de entrada, ejecuta `collectstatic` al construir y sirve los estáticos desde su CDN. La función corre en Fráncfort (`vercel.json`), la misma región que la base de datos de Neon.

La configuración que Vercel necesita son dos variables: `DJANGO_SECRET_KEY` y `DATABASE_URL` (la conexión con *pooling* de Neon, porque cada petición puede abrir una conexión nueva). Los dominios del despliegue se añaden solos a `ALLOWED_HOSTS` a partir de las variables de sistema de Vercel.

## Consecuencias

- Sin servidor encendido: cada petición es una función. El arranque en frío de Django es de uno o dos segundos.
- Docker Compose sigue siendo el entorno local completo, con Celery. En producción no hay Celery: la recogida es el flujo programado de GitHub Actions.
- Vercel Hobby es para uso no comercial, que es el caso.
- La imagen de Docker sigue funcionando (CI la construye), así que se puede mover a cualquier sitio que ejecute contenedores.

## Alternativas descartadas

- **Render, Koyeb (gratis)**: duermen el servidor; la primera visita tarda 30–60 s.
- **Fly.io, Railway, Google Cloud Run**: piden tarjeta.
- **PythonAnywhere (gratis)**: solo permite salir a una lista de dominios y no deja conectar con una base de datos externa como Neon.
