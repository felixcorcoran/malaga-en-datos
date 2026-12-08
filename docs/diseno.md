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

## Cerca de ti

Capas de puntos del Ayuntamiento, importadas una vez a la semana con `manage.py import_places` (flujo `weekly.yml`) en el modelo `cerca.Place`:

| Capa | Fichero | Notas |
|---|---|---|
| Paradas de la EMT | `transporte/EMT/EMTLineasYParadas/lineasyparadas.csv` | Una fila por parada y línea; se agrupa en una parada con sus líneas |
| Desfibriladores | `da_desfibriladores-4326.geojson` | Los que van en autobuses no tienen id y se mueven: se descartan |
| Aparcamientos de bici | `transporte/trafico/da_aparcamientosBici-4326.geojson` | Con número de plazas |
| Paradas de taxi | `transporte/paradasTaxis/da_transporte_paradasTaxi-4326.geojson` | Con horario |
| Wifi municipal | `urbanismoEInfraestructura/sedesWifi/da_sedesWifi-4326.geojson` | |

La capa de fuentes de agua potable existe en el portal pero su GeoJSON y su CSV vienen vacíos (diciembre de 2026). La búsqueda se explica en [0008](decisiones/0008-cerca-de-ti-sin-geodjango.md).

## Presupuestos

Un CSV por año en el portal (dataset `presupuestos-<año>`), importado entero cada semana con `manage.py import_budgets` en `BudgetLine` (todas las líneas) y `BudgetYear` (una fila por año). La página muestra solo al Ayuntamiento (entidad `77777` hasta 2018, `2` desde 2019), por política de gasto y capítulo, comparado con el año anterior. El fichero de 2024 viene sin el Ayuntamiento y no se muestra. Detalles en [0009](decisiones/0009-presupuestos-del-ayuntamiento.md).

Las descargas reintentan dos veces (a los 2 y 5 segundos) cuando el portal responde 429 o 5xx: si recibe varias peticiones seguidas, a veces contesta 503.

## Andalucía

Lo de toda Andalucía sale solo de fuentes iguales para todos los municipios.

- **Cuentas de los ayuntamientos:** las liquidaciones que publica el Ministerio de Hacienda en CONPREL, una base de datos Access por año. `manage.py import_accounts` la descarga, la lee con `mdb-export` y guarda los ayuntamientos de toda España (consolidados con sus organismos autónomos) en `andalucia.Accounts` (totales, población y capítulos corrientes y de deuda); el desglose por capítulos y políticas de gasto (`andalucia.Amount`) solo para los andaluces, para caber en la base de datos gratuita ([0018](decisiones/0018-ayuntamientos-de-toda-espana.md)). Las páginas `/municipios/` y `/municipios/<código INE>/` comparan por habitante con la mediana de los municipios de tamaño parecido de la misma comunidad. Cada mes se reimportan los dos últimos años (flujo `accounts.yml`). Detalles en [0010](decisiones/0010-cuentas-de-los-ayuntamientos-andaluces.md). Del mismo fichero sale el remanente de tesorería y la caja de cada ayuntamiento, y con los capítulos se calcula su ahorro neto y sus préstamos ([0015](decisiones/0015-salud-financiera-de-los-ayuntamientos.md)). El mismo comando importa los presupuestos iniciales (lo aprobado al empezar el año) en `andalucia.InitialBudget` e `InitialAmount` ([0014](decisiones/0014-presupuestos-iniciales-andaluces.md)).
- **Autobuses metropolitanos:** el GTFS unificado de los nueve consorcios de transporte, importado cada semana con `manage.py import_transport` en `transporte.Area`, `Route` (con viajes de un miércoles normal y el recorrido para el mapa), `Stop` y `RouteStop`. Las próximas salidas de cada parada se piden a la API de los consorcios al abrir la página, con un minuto de caché. Páginas en `/transporte/`. Detalles en [0011](decisiones/0011-autobuses-metropolitanos.md).

## Descargas, estado e inflación

- `/datos/`: la historia guardada en CSV (aparcamientos por aparcamiento y mes, autobuses por mes, cuentas andaluzas por año), generada al vuelo.
- `/estado/`: cuándo se leyó cada fuente por última vez y qué ha fallado en las últimas 24 horas.
- `precios.PriceIndex`: IPC medio anual del INE, para mostrar importes en euros constantes.
- `/sitemap.xml` y `/robots.txt`.

Detalles en [0012](decisiones/0012-descargas-estado-e-inflacion.md).

## Decisiones

Ver [decisiones/](decisiones/).
