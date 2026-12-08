# 0013. Previsión de plazas libres y cuánto acierta

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Saber cuántas plazas hay ahora sirve de poco si vas a llegar dentro de una hora. Con unas semanas de lecturas cada 5 minutos se puede dar una previsión. Pero una previsión sin decir cuánto se equivoca no merece confianza.

## Decisión

- **Previsión sencilla y explicable** (`movilidad/forecast.py`):
  - se parte de lo habitual para ese día de la semana y esa hora (media de las 8 semanas anteriores);
  - se suma la diferencia que hay ahora respecto a lo habitual, reducida a la mitad cada hora;
  - nunca baja de cero ni pasa del máximo de plazas libres visto;
  - solo para lo que queda del día, hasta 3 horas.
  
  Nada de modelos de aprendizaje automático: con pocas semanas de datos no ganarían a esto, y así cualquiera entiende de dónde sale el número.
- **Comprobación contra lo que pasó** (`movilidad/backtest.py`):
  - en los últimos 14 días, a cada hora en punto con una lectura, se repite la previsión con lo que se sabía entonces;
  - se compara con la media real de plazas libres de cada una de las 3 horas siguientes;
  - se puntúan igual dos formas sencillas de adivinar: «será lo habitual» y «seguirá como ahora»;
  - el error medio de las tres se guarda en `ForecastScore`, una fila por aparcamiento.
  
  Se recalcula cada semana (`check_forecasts`, en `weekly.yml`) y la ficha del aparcamiento lo muestra.

## Consecuencias

- La página dice con números si la previsión sirve, y si no mejora a las formas sencillas, también lo dice.
- La comprobación lee unas 4.000 lecturas por aparcamiento y día comprobado; una vez a la semana es poco trabajo para la base de datos.
- Con menos de una semana de historia no hay previsión ni comprobación.
