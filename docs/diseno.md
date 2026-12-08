# Diseño

## Qué problema resuelve

El portal de datos abiertos de Málaga publica el estado actual de la ciudad y lo sobrescribe cada pocos minutos. Sin historia no hay preguntas interesantes («¿cuándo se llena?», «¿cuántos autobuses hay a esta hora?»). Este proyecto guarda esa historia y, en fases siguientes, la explica con gráficas y mapas.

## Fuentes (fase 1)

| Fuente | Fichero | Cada cuánto cambia | Hora de la lectura |
|---|---|---|---|
| Plazas libres en aparcamientos municipales | `aparcamientos/ocupappublicosmun/ocupappublicosmun.csv` | ~5 min | Cabecera HTTP `Last-Modified` (el fichero no trae hora) |
| Catálogo de aparcamientos | `aparcamientos/ocupappublicosmun/catalogo.csv` | Casi nunca | — |
| Posición de los autobuses de la EMT | `transporte/EMT/EMTlineasUbicaciones/lineasyubicaciones.csv` | ~1 min | Columna `last_update`, hora de Madrid |

Rarezas de los ficheros que el código tiene en cuenta:

- El catálogo no incluye todos los aparcamientos con lecturas (faltan `SA` y `CR`). Se guardan igualmente, sin nombre y con `in_catalogue = False`.
- El catálogo pega la ciudad a la calle («Calle CervantesMálaga»); se arregla al leerlo.
- Las líneas de autobús llegan como `"1.0"`; se guardan como `"1"`. Las que llevan letra (`C1`, `N2`) se dejan como están.
- Las posiciones fuera de la zona de Málaga (por ejemplo `0,0`) se descartan y se cuentan como `skipped`.
- Las plazas libres negativas se descartan.

## Modelo de datos

- `CarPark`: código, nombre, dirección y coordenadas.
- `CarParkReading`: plazas libres de un aparcamiento a una hora. Única por (aparcamiento, hora).
- `BusPosition`: posición de un autobús a una hora, con línea, sentido y última parada. Única por (autobús, hora).
- `BusLineHour`: autobuses distintos de una línea en una hora. Se guarda siempre; es lo que queda de los autobuses cuando se borran las posiciones.
- `CollectionRun`: cada intento de recogida, con su resultado (`stored`, `unchanged`, `failed`), la hora de los datos, las filas guardadas y descartadas, y el error si lo hubo.

Las restricciones de unicidad hacen la recogida idempotente: si el trabajo corre dos veces sobre el mismo fichero, o dos ejecuciones se solapan, no hay duplicados.

## Recogida

`manage.py collect` hace todo el trabajo y es lo único que llaman tanto Celery beat (en Docker) como GitHub Actions (en producción). Por fuente:

1. Descarga el fichero. Un error HTTP o de red se guarda como `failed` y no detiene la otra fuente.
2. Lo analiza; las filas que no tienen sentido se cuentan, no rompen la recogida.
3. Si aparece un aparcamiento que no conoce, relee el catálogo.
4. Guarda las lecturas en una transacción y anota el resultado.

Si alguna fuente falla, el comando termina con error para que el trabajo programado se vea en rojo.

## Límites del plan gratuito

Neon gratis da 0,5 GB. Cálculo aproximado:

- Aparcamientos: 12 filas × 288 recogidas/día ≈ 3.500 filas al día. Se guardan todas, sin borrar.
- Autobuses: ~100–200 filas × 288 ≈ 30.000–60.000 filas al día. Se borran a los 30 días (`BUS_POSITIONS_KEEP_DAYS`), después de resumirlas por línea y hora en `BusLineHour`.

## Decisiones

Ver [decisiones/](decisiones/).
