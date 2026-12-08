# 0018. Ayuntamientos de toda España

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

El fichero de CONPREL que ya descargamos cada año trae todos los ayuntamientos de España, no solo los andaluces: unos 6.800 por año frente a unos 780. Leerlos todos no cuesta más descarga.

Lo que sí cuesta es espacio. La base de datos gratuita de Neon tiene 0,5 GB y ya guarda la historia de aparcamientos y autobuses. Medido en local:

- una fila de `Accounts` ocupa unos 310 bytes con sus índices;
- cada ayuntamiento y año tiene unas 27 filas de desglose (`Amount`: capítulos y políticas), de unos 190 bytes cada una;
- los presupuestos iniciales, otras tantas filas en `InitialAmount`, de unos 120 bytes.

Con los 6.800 ayuntamientos y los años desde 2014, el desglose solo de las liquidaciones pasaría de 400 MB. Con los presupuestos iniciales, de 1 GB. No cabe.

## Decisión

- Se importan todos los ayuntamientos de España, cada año y desde 2014, con sus totales: población, gasto e ingreso previstos y realizados, remanente y caja. Son unos 3,5 MB por año, sumando liquidaciones y presupuestos iniciales.
- `Accounts` guarda además las sumas que necesita la salud financiera: ingresos corrientes (capítulos 1 a 5), gastos corrientes (1 a 4), intereses (3), préstamos devueltos (gasto 9) y recibidos (ingreso 9). Así la salud financiera sale para todos, sin desglose. La migración las rellena desde el desglose de las filas ya guardadas.
- El desglose por capítulos y políticas (`Amount`, `InitialAmount`) se guarda solo para las comunidades de `importer.DETAILED`, que hoy es solo Andalucía.
- Cada provincia pertenece a una comunidad (`Region`, con el código de CONPREL). Lo «típico» se calcula con los municipios del mismo tamaño **en la misma comunidad**: las competencias no se reparten igual en todas (en el País Vasco y Navarra las diputaciones forales pagan cosas que en otras paga el ayuntamiento), y para un ayuntamiento andaluz el resultado es el mismo que antes.
- Las páginas pasan de `/andalucia/` a `/municipios/`, con filtro por comunidad (`?ccaa=andalucia`) y resumen por comunidades o, dentro de una, por provincias. Las direcciones antiguas redirigen con un 301; la de la descarga CSV antigua sigue sirviendo el fichero.
- La descarga CSV añade la comunidad y las sumas nuevas; las columnas de políticas van vacías fuera de Andalucía.

## Consecuencias

- Toda la historia de España añade unos 45 MB (unos 150 MB contando el desglose andaluz), dentro del margen de la base gratuita.
- Fuera de Andalucía la ficha no tiene «En qué gastó» ni las políticas del presupuesto inicial, y lo explica con un enlace a CONPREL. Añadir otra comunidad es poner su código en `DETAILED` y reimportar: cuesta unos 11 MB por cada 100 ayuntamientos con toda su historia.
- Para tener las comunidades y las sumas nuevas de todos los años hay que lanzar una vez el flujo *Council accounts* con `years` = `all`. Leer y guardar un año de liquidaciones y otro de presupuestos de toda España tarda unos 4 minutos y medio en local, así que la carga completa cabe en el límite del flujo (4 horas).
