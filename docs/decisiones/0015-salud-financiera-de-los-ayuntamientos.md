# 0015. Salud financiera de los ayuntamientos

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Lo que gasta un ayuntamiento no dice si puede permitírselo. Las preguntas habituales son cuánto le sobra cada año, cuánto dinero tiene guardado y si se endeuda más o menos.

Hacienda publica la deuda viva de cada ayuntamiento, pero en informes PDF. Su web, además, no responde a la recogida automática desde nuestro entorno. Las cuentas de CONPREL, en cambio, son uniformes para todos y ya las leemos.

## Decisión

- Del fichero de liquidaciones se lee también `tb_remanente`, solo para el ayuntamiento (sin sus organismos):
  - el remanente de tesorería para gastos generales (código `0`): lo que le queda para gastar libremente al cerrar el año;
  - los fondos líquidos (código `011`): el dinero en caja.

  Se guardan en `Accounts.treasury_surplus` y `Accounts.cash`. Si un año no trae la tabla, las cuentas se importan igual, sin esos dos datos.
- Con los capítulos ya guardados se calculan:
  - el ahorro neto: ingresos corrientes (capítulos 1 a 5) menos gastos corrientes (1 a 4) y devolución de préstamos (9);
  - lo que pidió prestado (ingresos del capítulo 9), lo que devolvió (gastos del capítulo 9) y los intereses (gastos del capítulo 3).
- La ficha de cada ayuntamiento lo muestra en «Su salud financiera», por habitante y con la mediana de los municipios de su tamaño.
- La descarga CSV de cuentas añade el remanente y la caja.

## Consecuencias

- Es una aproximación propia, no el ahorro neto legal (que usa la anualidad teórica de la deuda), y la página lo explica.
- No hay deuda total. Si Hacienda la publica en un formato que se pueda leer, irá en otra fuente.
- Los años ya importados necesitan reimportarse para tener remanente: basta con lanzar el flujo de cuentas con `years=all`.
