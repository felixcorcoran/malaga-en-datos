# 0021. Escalas de cruceros del Puerto

Estado: Aceptada. Fecha: 10/12/2026.

## Contexto

Los días con varios cruceros en el puerto se notan en el centro. La idea a largo plazo es avisar con antelación de los días más llenos, cruzando las escalas con la ocupación de los aparcamientos. Para eso primero hace falta guardar las escalas: sin historial no hay nada que comparar.

La Autoridad Portuaria publica una «Previsión de cruceros» en su web. No es un conjunto de datos abierto: la tabla se rellena con una llamada AJAX de WordPress (`admin-ajax.php`, acción `get_prevision_turistas_by_date`) que devuelve un mes en JSON. Al probarla:

- responde también para meses pasados, al menos desde enero de 2023, unas 300 escalas al año;
- hacia delante, solo el mes en curso y a veces el siguiente;
- los pasajeros son la capacidad del barco, no cuántos bajan, y alguna escala no la trae;
- las fechas vienen como «dd/mm HH:MM», sin año;
- su `robots.txt` permite el acceso general (`Allow: /`) y solo reserva el entrenamiento de IA.

El listado de comercios de «Málaga Cruise Shop» del portal del Ayuntamiento existe, pero sus ficheros están vacíos (0 bytes) a fecha de hoy.

## Decisión

- Nueva app `cruceros`:
  - `port.py` lee y traduce la respuesta. El año de cada fecha es el más cercano al mes consultado, así una escala que empieza el 30/12 y termina el 02/01 queda bien.
  - Cada escala es única por barco y día de llegada. Si el Puerto cambia la hora, se actualiza la misma fila.
  - Una escala futura que desaparece de la previsión se marca como retirada, no se borra. Si vuelve, se desmarca. Una respuesta vacía no retira nada: es más probable que el mes no esté publicado que que se cancelen todos los barcos.
  - Las filas que no se pueden leer (por ejemplo, salida anterior a la llegada) se saltan y se cuentan. Las que no traen pasajeros se guardan sin ese dato.
- `manage.py collect_cruises` lee este mes y el siguiente. Corre dentro del trabajo de cada 5 minutos con `--every 6`: solo pregunta al Puerto si no lo ha hecho en las últimas 6 horas, haya ido bien o mal. Además, en cada ejecución lee hasta 6 meses pasados que aún no estén guardados, del más antiguo al más reciente, hasta completar desde enero de 2023. Un mes que falla se reintenta a las 6 horas. Leerlo todo de una vez no cabe en los 5 minutos del trabajo: la primera versión lo intentó y se cortó a mitad. `--since` lo repite a mano.
- Página `/cruceros/`: los días de las próximas 5 semanas con barcos en el puerto, sus horas y la suma de su capacidad, con el aviso de que es capacidad y no gente en la calle. Se cita la fuente.
- La página de estado muestra cuántas escalas hay guardadas y cuándo se leyó la previsión por última vez.

## Consecuencias

- Hay historial de escalas desde 2023, pero el de aparcamientos empieza en diciembre de 2026. Comparar ambos necesitará unas semanas o meses de datos.
- Todavía no hay niveles («tranquilo», «lleno») ni previsión: se pondrán cuando los datos digan dónde están los umbrales y la página de acierto pueda medirlos.
- La fuente no es un dato abierto con licencia: si el Puerto cambia su web, la recogida fallará, se verá en rojo en Actions y en la página de estado, y habrá que adaptar `port.py`.
- Los comercios de «Málaga Cruise Shop» quedan fuera hasta que el Ayuntamiento publique el fichero con datos.
