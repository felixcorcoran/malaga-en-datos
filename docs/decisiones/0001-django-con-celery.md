# 0001. Django, con Celery para el trabajo periódico

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

El proyecto tiene que recoger datos cada pocos minutos, guardarlos en Postgres y, más adelante, mostrarlos en páginas con mapas y gráficas. También sirve para demostrar Django, Docker y trabajo con datos en Python, que no aparecen en los otros proyectos del portfolio (FastAPI en inbox-agent, una librería en plazos).

## Decisión

Django 6.1 con su ORM y su admin, Celery con Redis para el trabajo periódico en local, y todo en Docker Compose (Django, worker, beat, Postgres con PostGIS y Redis).

La lógica de recogida no depende de Celery: vive en `movilidad/collect.py` y la expone `manage.py collect`. Las tareas de Celery son envoltorios de una línea.

## Consecuencias

- El admin de Django da, sin escribir nada, una forma de mirar lecturas y fallos de recogida.
- GeoDjango está a mano para la sección «Cerca de ti».
- Como la recogida es un comando, se puede programar en cualquier sitio que ejecute Python ([0003](0003-recogida-en-github-actions.md)).

## Alternativas descartadas

- **FastAPI otra vez**: ya está en el portfolio, y aquí el admin y el ORM con migraciones ahorran trabajo.
- **Solo cron, sin Celery**: más sencillo, pero el objetivo incluye enseñar un montaje con colas que es habitual en empresas con Django.
