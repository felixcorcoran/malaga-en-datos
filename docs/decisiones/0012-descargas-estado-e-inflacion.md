# 0012. Descargas, estado de los datos e inflación

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Lo que hace único al proyecto es la historia que guarda: el Ayuntamiento solo publica el momento actual. Esa historia solo sirve a otros si se puede descargar. Además, con varias fuentes y tres flujos programados, hace falta ver de un vistazo si algo ha dejado de funcionar. Y comparar presupuestos de 2011 con los de 2026 en euros corrientes engaña: los precios han subido más de un 30 %.

## Decisión

- **Descargas en CSV** en `/datos/`, servidas en streaming por la propia web:
  - lecturas de cada aparcamiento, un fichero por aparcamiento y mes (unas 9.000 filas, bajo el límite de respuesta de Vercel);
  - resúmenes por línea y hora de la EMT, un fichero por mes;
  - cuentas de los ayuntamientos andaluces, un fichero por año, con una columna por política de gasto.
  Los meses cerrados se marcan como cacheables un día; el mes en curso, cinco minutos.
- **Estado de los datos** en `/estado/`: última recogida con datos nuevos, último intento, intentos y fallos en 24 horas (de `CollectionRun`), filas guardadas y última importación de cada fuente semanal o mensual. Una recogida con más de 30 minutos sin datos nuevos sale «con retraso».
- **Inflación** con el IPC del INE (serie `IPC290751`, base 2025, mensual), como media anual en `precios.PriceIndex`. Se importa cada semana con los presupuestos. Las páginas de presupuestos y de cada ayuntamiento ofrecen «euros de cada año» o «euros de <último año completo>», y el cambio respecto al año anterior se da también descontando la inflación. Los años posteriores al último IPC publicado no se ajustan más allá de él.
- **Sitemap y robots.txt** para que los buscadores encuentren las fichas de municipios, líneas y paradas.

## Consecuencias

- Las descargas no cuestan almacenamiento extra: se generan de lo guardado.
- El ajuste por inflación usa el IPC general nacional, no uno local: es una aproximación, y la página lo dice.
- Si el INE cambia de base, la serie cambia de código y habrá que actualizarlo en `precios/ine.py`.
