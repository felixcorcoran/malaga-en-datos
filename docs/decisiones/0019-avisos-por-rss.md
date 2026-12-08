# 0019. Avisos por RSS

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Quien sigue un dato quiere saber cuándo cambia: cuándo llegan las cuentas de su ayuntamiento, o qué días se llena el aparcamiento al que va. Avisar por correo o por notificaciones pide guardar direcciones, gestionar bajas y un servicio de envío, y nada de eso cabe en el principio de coste cero sin datos personales.

## Decisión

- Avisos por RSS, con el generador de Django (`django.contrib.syndication`), en `datos/feeds.py`:
  - `/avisos/novedades.xml`: cada año de cuentas y de presupuestos iniciales de los ayuntamientos, y cada presupuesto de Málaga, según se importa;
  - `/avisos/municipios/<código INE>.xml`: las cuentas y los presupuestos de un ayuntamiento;
  - `/avisos/aparcamientos/<código>.xml`: los días de las dos últimas semanas en que el aparcamiento se llenó, contando como lleno 5 plazas libres o menos (algunos nunca llegan a cero).
- Cada elemento tiene un `guid` fijo (por ejemplo `cuentas-2024` o `CERV-lleno-2026-12-07`): al reimportar un año cambia su fecha, pero el lector no lo muestra dos veces.
- Las páginas lo anuncian con `<link rel="alternate">`, que los lectores descubren solos, y con un enlace visible. La página de descargas lo explica.

## Consecuencias

- Sin cuentas, sin correos y sin datos personales: el lector de cada uno pregunta cuando quiere.
- Los avisos de aparcamiento llegan cuando el lector consulta, no al momento. Sirven para ver qué días se llena, no para salir corriendo.
- No avisa de que un ayuntamiento concreto haya enviado tarde sus cuentas de un año ya publicado: el aviso sale con el año, y luego solo cambia la fecha.
