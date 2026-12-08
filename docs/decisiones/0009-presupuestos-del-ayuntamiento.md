# 0009. Presupuestos: solo el Ayuntamiento, por políticas de gasto y capítulos

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

El portal publica un CSV por año (2011–2026) con el presupuesto aprobado: tipo (gasto o ingreso), entidad, orgánico, programa, económico e importe. Solo trae códigos, sin nombres.

- Cada fichero incluye al Ayuntamiento y a sus organismos y empresas. Sumarlos todos cuenta dos veces el dinero que el Ayuntamiento les transfiere.
- El código del Ayuntamiento cambia: `77777` hasta 2018, `2` desde 2019.
- El fichero de 2024 está incompleto (1.471 líneas, sin el Ayuntamiento).
- Los formatos varían entre años: importes con coma decimal o enteros, cabeceras con y sin tilde, programas que pierden el cero inicial (`111` por `0111`).

## Decisión

- Guardar todas las líneas tal cual (`BudgetLine`, unas 9.000 por año) y un registro por año (`BudgetYear`) con el código del Ayuntamiento en ese fichero, o vacío si falta.
- Mostrar solo el Ayuntamiento. Lo que pasa a sus organismos y empresas aparece como transferencias, en la política que corresponda (la EMT, en «Transporte público»).
- Agrupar por política de gasto (dos primeras cifras del programa) y por capítulo (primera cifra del económico), con los nombres de la clasificación oficial: Orden EHA/3565/2008, modificada por la Orden HAP/419/2014. Las cifras más finas (programas, conceptos) quedan guardadas para más adelante.
- Los años sin el Ayuntamiento no se muestran y la página lo dice.
- `manage.py import_budgets` busca cada año en la API del portal (`presupuestos-<año>`) y lo reemplaza entero. Corre una vez a la semana (flujo `weekly.yml`).

## Consecuencias

- Las cifras son las previstas, no las ejecutadas. El portal no publica la liquidación en el mismo formato.
- No hay ajuste por inflación ni por habitante. Sería el siguiente paso, con el IPC y el padrón del INE.
- Si el portal arregla el fichero de 2024, la importación semanal lo recogerá sola.
