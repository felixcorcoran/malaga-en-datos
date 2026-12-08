# 0017. Cercanías en tiempo real

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

La idea era enseñar dónde va cada autobús metropolitano. Los consorcios de transporte de Andalucía (CTAN) solo publican horarios: su API no tiene posiciones de vehículos. La única red de Andalucía con posiciones reales en datos abiertos, además de la EMT de Málaga (que ya recogemos), es Cercanías de Renfe en Málaga, Sevilla y Cádiz.

## Decisión

- **Estaciones y líneas** desde el GTFS de Cercanías de Renfe (`fomento_transit.zip`, unos 15 MB, CC BY 4.0):
  - el núcleo sale del principio de `route_id`: 30 Sevilla, 31 Cádiz, 32 Málaga;
  - cada estación queda ligada a su núcleo por los viajes que paran en ella. `stop_times` ocupa unos 280 MB descomprimido, pero se lee línea a línea en un par de segundos;
  - se guardan en `Station` y `TrainLine`, en la misma ejecución semanal que el bus metropolitano (`import_transport`).
- **Trenes en directo** desde el GTFS-realtime de Renfe en JSON (`vehicle_positions.json` y `trip_updates.json`):
  - se piden al abrir la página `/transporte/cercanias/` (o `/transporte/cercanias/<núcleo>/`) y se guardan 20 segundos en caché;
  - un tren se muestra si va hacia, o está en, una estación andaluza;
  - el retraso sale de `trip_updates`; si ese fichero falla, los trenes se enseñan igual, sin retraso.
- **No se guarda la historia** de posiciones: sería otro volumen de datos como el de la EMT, y de momento no aporta lo bastante.

## Consecuencias

- Cada visita (como mucho una cada 20 segundos por instancia) hace dos peticiones a Renfe.
- Si Renfe cambia los códigos de núcleo o deja de publicar el JSON, la página dice que no ha podido consultar y el resto de la web sigue igual.
- Si algún consorcio publica algún día posiciones de autobuses, irían en el mismo sitio.
