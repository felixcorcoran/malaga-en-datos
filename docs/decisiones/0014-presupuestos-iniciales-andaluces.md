# 0014. Presupuestos iniciales de los ayuntamientos andaluces

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Las cuentas liquidadas (ADR 0010) dicen lo que se gastó, pero llegan con más de un año de retraso: en diciembre de 2026 lo último completo es 2024. Hacienda publica también, en CONPREL, los presupuestos iniciales: lo que cada ayuntamiento aprobó al empezar el año. El de 2026 ya está, con 745 de los 785 municipios andaluces.

## Decisión

- Se importa la base de datos «Presupuestos» de CONPREL con el mismo lector:
  - mismas tablas (`tb_inventario`, `tb_economica_cons`, `tb_funcional_cons`) y mismos niveles (capítulo y política de gasto);
  - una sola columna de importe.
- Se guarda aparte de las cuentas, en `InitialBudgetYear`, `InitialBudget` e `InitialAmount`. Son cosas distintas, y mezclarlas en `Accounts` llenaría de nulos el modelo y las consultas.
- `import_accounts` importa los dos tipos: por defecto, los dos años más recientes de cada uno. `--only settled|initial` importa uno solo. El flujo mensual no cambia.
- La ficha de cada ayuntamiento añade dos secciones:
  - «Lo que aprobó para <año>»: el presupuesto inicial más reciente, por habitante y por políticas, con el cambio respecto al del año anterior;
  - «Lo previsto y lo gastado»: cada año con presupuesto y cuentas, con lo aprobado al empezar, tras las modificaciones y lo gastado.

## Consecuencias

- Unas 32.000 filas más por año. Con todos los años desde 2014 son unos 450.000, que caben de sobra en el plan gratuito de Neon.
- Cargar todo la primera vez tarda más (unos 90 minutos), así que el flujo tiene ahora 4 horas de margen.
- Un ayuntamiento que no envió su presupuesto no muestra la sección; no se inventa nada.
