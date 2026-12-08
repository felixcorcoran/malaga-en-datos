# 0011. Autobuses metropolitanos: el GTFS de los consorcios, y la API solo para las salidas

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

La Red de Consorcios de Transporte de Andalucía agrupa los nueve consorcios de transporte metropolitano (Sevilla, Bahía de Cádiz, Granada, Málaga, Campo de Gibraltar, Almería, Jaén, Córdoba y Costa de Huelva). Es la segunda fuente igual para toda Andalucía, después de las cuentas de los ayuntamientos ([0010](0010-cuentas-de-los-ayuntamientos-andaluces.md)).

Su [portal de datos abiertos](https://api.ctan.es/) ofrece dos cosas:

- Un **GTFS unificado** de los nueve consorcios (`/v1/datos/UNIFICADO/gtfs.zip`, unos 5 MB, se actualiza cada día): unas 500 líneas, 5.000 paradas, recorridos y horarios.
- Una **API JSON** por consorcio (`/v1/Consorcios/{n}/...`): líneas, paradas, horarios y, para cada parada, los servicios que salen en una franja de tiempo. Son horas de horario, no posiciones en tiempo real.

Los identificadores son los mismos en los dos: la línea `4_1` del GTFS es la línea 1 del consorcio 4 en la API. Sevilla escribe el código público dentro del nombre («1061» / «M-106 Carmona…»).

La reutilización está autorizada (Ley 37/2007) citando la fuente: «Información proporcionada por el Portal de Datos Abiertos de la Red de Consorcios de Transporte de Andalucía».

## Decisión

- Importar el **GTFS** una vez a la semana (`manage.py import_transport`, trabajo `transport` de `weekly.yml`), reemplazándolo entero en una transacción: consorcios, líneas, paradas y, para cada línea y sentido, las paradas de su viaje más largo y su recorrido reducido a 200 puntos. Una sola descarga en lugar de cientos de llamadas a la API.
- Guardar cuántos viajes hace cada línea **un miércoles normal** (el siguiente a la importación, con las excepciones del calendario): dice más que la lista de horarios y cabe en un número.
- No guardar los horarios completos (`stop_times`, 13 MB). Las **próximas salidas** de una parada se piden a la API al abrir su página, para la hora siguiente, y se guardan un minuto en caché.
- Si la API no responde, la página lo dice y enseña el resto.

## Consecuencias

- La importación tarda unos segundos y ocupa poco (unas 16.000 filas de paradas por línea).
- Las salidas dependen de que la API funcione en ese momento; no hay histórico de horarios.
- Los trenes de Cercanías y los metros no están en este GTFS.
