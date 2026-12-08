# 0010. Andalucía: cuentas liquidadas de los ayuntamientos, desde CONPREL

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Ampliar el proyecto a toda Andalucía solo tiene sentido con fuentes iguales para todos los municipios. Los portales de datos abiertos de cada ayuntamiento publican cosas distintas, en formatos distintos, y la mayoría de los 785 municipios andaluces no tiene portal. Málaga sigue siendo el ejemplo en profundidad; lo andaluz se añade donde hay una fuente común.

El Ministerio de Hacienda publica en [CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL) los presupuestos y las liquidaciones de todas las entidades locales de España:

- Una base de datos Access por año y tipo (unos 55 MB comprimidos, 450 MB sin comprimir), desde 2002 las liquidaciones y desde 2005 los presupuestos. `POST /Consulta/ExisteFichero` dice si un año está publicado.
- Trae la población del padrón de cada municipio y las cifras consolidadas (ayuntamiento y organismos autónomos, sin transferencias internas).
- En la liquidación, cada código económico tiene el presupuesto definitivo (`imported`) y lo gastado o ingresado de verdad (`importer`, obligaciones y derechos reconocidos). Por programas solo hay lo gastado.
- Desde 2014 todos los municipios, también los de menos de 5.000 habitantes, informan con el mismo detalle.
- Los años recientes se completan poco a poco: de 2024 hay, a finales de 2026, 696 ayuntamientos andaluces.

## Decisión

- Usar las **liquidaciones** desde 2014: lo que de verdad se gastó, comparado con lo previsto. El presupuesto aprobado de Málaga sigue en «Presupuestos», que tiene más detalle.
- Guardar solo los **ayuntamientos andaluces** (comunidad `01`, tipo de entidad `AA`), consolidados, a nivel de capítulo (gastos e ingresos) y de política de gasto. Unas 22.000 cifras por año: cabe de sobra en el plan gratuito de Neon. Los totales de cada año van en `Accounts`, para ordenar listas sin sumar.
- Leer el Access con `mdb-export` (paquete `mdbtools`), en streaming, sin cargar la base entera en memoria. Los códigos vienen a todos los niveles (capítulo `1`, artículo `12`…): se lee un solo nivel para no contar dos veces.
- Comparar **por habitante** y con municipios **de tamaño parecido** (seis tramos de población), con la mediana: los pueblos pequeños tienen más gasto por habitante y una media se iría con las ciudades grandes.
- `manage.py import_accounts` reimporta cada mes los dos años más recientes (flujo `accounts.yml`); `--all`, o el flujo a mano con `years: all`, carga todos desde 2014. Cada año se reemplaza entero en una transacción, y si algo falla se queda lo que había.

## Consecuencias

- La primera carga de todos los años tarda alrededor de una hora en GitHub Actions (unos 3 minutos por año en leer el Access, más la descarga). Las mensuales, unos 10 minutos.
- No hay empresas municipales (no están en el consolidado) ni ajuste por inflación.
- Los municipios que no envían sus cuentas no aparecen ese año; la página dice cuántos hay.
- La misma fuente sirve para otras comunidades cambiando el código `01`, si algún día se quiere.
