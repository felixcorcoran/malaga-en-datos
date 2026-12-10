# Málaga en datos

Los datos abiertos del Ayuntamiento de Málaga, guardados a lo largo del tiempo y explicados.

El portal [datosabiertos.malaga.eu](https://datosabiertos.malaga.eu) publica cómo está la ciudad *ahora*: cuántas plazas libres quedan en cada aparcamiento municipal, dónde está cada autobús de la EMT. No guarda el pasado. Este proyecto lo recoge cada 5 minutos para poder responder preguntas que el portal no puede: ¿a qué hora se llena el aparcamiento de Cervantes un sábado? ¿Cuántos autobuses de la línea 1 hay en la calle a las 8 de la mañana?

[English](README.en.md)

En marcha en **https://malagaendatos.felixcorcoran.es**.

| Portada | Cuentas de un ayuntamiento |
|---|---|
| ![Portada con plazas libres y autobuses en la calle](docs/capturas/portada.png) | ![Cuentas de Málaga en 2025 comparadas con municipios de su tamaño](docs/capturas/ayuntamiento.png) |
| **Aparcamientos** | **Ayuntamientos de España** |
| ![Plazas libres de cada aparcamiento municipal, en lista y en el mapa](docs/capturas/aparcamientos.png) | ![Gasto por habitante de cada comunidad autónoma](docs/capturas/municipios.png) |

**En el móvil**<br><img src="docs/capturas/movil.png" alt="Ficha de Málaga en el móvil" width="260">

## Estado

- **Recogida:** aparcamientos y autobuses, cada 5 minutos, con registro de cada intento. Funcionando desde el 8 de diciembre de 2026.
- **Moverse:** plazas libres ahora en cada aparcamiento, autobuses por línea en un mapa, cada día comparado con un día normal de la misma semana, una previsión de plazas para las próximas horas y cuánto ha acertado en las dos últimas semanas.

- **Cerca de ti:** paradas de autobús con sus líneas, desfibriladores, aparcamientos de bici, paradas de taxi y wifi municipal a menos de 800 m de tu ubicación, de un barrio o de cualquier punto del mapa.

- **Presupuestos:** en qué prevé gastar el Ayuntamiento cada año desde 2011, por áreas y tipo de gasto, de dónde sale el dinero y cómo cambia de un año a otro.
- **Ayuntamientos de España:** lo que de verdad gastó cada ayuntamiento desde 2014, por habitante, qué parte de lo previsto llegó a gastar y cómo queda frente a los municipios de su tamaño en su comunidad; los andaluces, también por áreas y capítulos. Su salud financiera (ahorro neto, remanente de tesorería, préstamos pedidos y devueltos). También lo que cada uno aprobó gastar al empezar el año, ya con el presupuesto de 2026, frente a lo que acabó gastando. Datos del Ministerio de Hacienda (CONPREL).
- **Cruceros en el puerto:** qué barcos hacen escala en Málaga las próximas semanas, día a día, con su capacidad y sus horas. Se guarda cada escala desde 2023 para poder ver, con el tiempo, si los días de cruceros se notan en el centro.
- **Avisos por RSS:** novedades de cuentas y presupuestos, las de cada ayuntamiento y los días que se llena cada aparcamiento, sin cuentas ni correos.
- **Comparar ayuntamientos:** hasta cuatro municipios lado a lado, por habitante (los andaluces, área por área).
- **Datos descargables y estado:** toda la historia guardada en CSV (`/datos/`) y una página que dice si cada fuente está al día (`/estado/`). Los importes se pueden ver descontando la inflación (IPC del INE).
- **Cercanías ahora:** dónde está cada tren de Cercanías de Málaga, Sevilla y Cádiz y cuánto retraso lleva, con los datos en tiempo real de Renfe. Los consorcios de autobuses no publican posiciones, solo horarios.
- **Imágenes para compartir:** cada ayuntamiento y cada aparcamiento tienen su propia vista previa con la cifra principal cuando se comparte el enlace.
- **Bus metropolitano:** las líneas y paradas de los nueve consorcios de transporte metropolitano de Andalucía, con su recorrido, cuántos viajes hacen un día laborable y qué sale en la próxima hora de cada parada.

Después vendrán:

- **El día a día**: el resto de conjuntos de datos que merezcan la pena.

## Cómo funciona

```
datosabiertos.malaga.eu ──(cada 5 min)──▶ manage.py collect ──▶ Postgres
                                          (Celery beat en local,
                                           GitHub Actions en producción)
```

- `movilidad/sources.py` lee los CSV del portal. El análisis es puro y está probado con copias reales de los ficheros.
- `movilidad/collect.py` guarda las lecturas. Recoger dos veces el mismo fichero no duplica nada: cada lectura es única por la hora a la que el Ayuntamiento la publicó.
- Cada intento queda en la tabla `CollectionRun` (guardado, sin cambios o fallido), así que los huecos se ven.
- Las posiciones de autobús en bruto se borran a los 30 días para caber en el plan gratuito de Neon.

Más detalle en [docs/diseno.md](docs/diseno.md) y en las [decisiones](docs/decisiones/).

## En local

Con Docker:

```sh
docker compose up --build
```

Levanta la web en http://localhost:8000, Postgres con PostGIS (puerto 5433), Redis, un worker de Celery y Celery beat, que recoge los datos cada 5 minutos. El admin está en `/admin` (crea un usuario con `docker compose exec web python manage.py createsuperuser`). Las capas de «Cerca de ti» se cargan una vez a la semana; la primera vez, con `docker compose exec web python manage.py import_places`; igual con `import_budgets`.

Sin Docker, con [uv](https://docs.astral.sh/uv/) y un Postgres propio:

```sh
cp .env.example .env
uv sync
uv run python manage.py migrate
uv run python manage.py collect            # aparcamientos y autobuses
uv run python manage.py collect buses      # solo autobuses
uv run python manage.py collect --prune    # y borra posiciones antiguas
uv run python manage.py collect_cruises    # escalas de cruceros de este mes y el siguiente (y, poco a poco, el historial desde 2023)
uv run python manage.py import_places      # capas de «Cerca de ti» (una vez a la semana)
uv run python manage.py check_forecasts    # cuánto acierta la previsión de plazas (una vez a la semana)
uv run python manage.py import_budgets     # presupuestos desde 2011 (una vez a la semana)
uv run python manage.py import_prices      # IPC del INE, para ver importes sin inflación (una vez a la semana)
uv run python manage.py import_transport   # líneas y paradas de los consorcios de transporte (una vez a la semana)
uv run python manage.py import_accounts    # cuentas y presupuestos iniciales de los ayuntamientos de España, últimos dos años (necesita mdbtools; --all para todos desde 2014)
```

`collect` termina con error si alguna fuente falla, para que un trabajo programado se vea en rojo.

## Pruebas

```sh
DJANGO_DEBUG=true uv run pytest
uv run ruff check && uv run ruff format --check && uv run mypy .
```

Las pruebas usan un servidor falso con copias de los ficheros reales; no llaman al portal.

## Producción

La web se publica en [Vercel](https://vercel.com) ([decisión 0007](docs/decisiones/0007-web-en-vercel.md)). Para publicarla: *Add New → Project*, importa este repositorio, y añade las variables `DJANGO_SECRET_KEY` (una cadena larga aleatoria) y `DATABASE_URL` (la conexión de Neon **con** *pooling*). Vercel detecta Django y hace el resto.

Con un dominio propio (*Settings → Domains*), añade también, solo para *Production*, `DJANGO_ALLOWED_HOSTS` con el dominio (`malagaendatos.felixcorcoran.es`) y `DJANGO_CSRF_TRUSTED_ORIGINS` con su dirección (`https://malagaendatos.felixcorcoran.es`), y vuelve a desplegar. Los dominios `.vercel.app` ya los acepta sin más.

La recogida corre en GitHub Actions ([`collect.yml`](.github/workflows/collect.yml)) cada 5 minutos y escribe en Neon. Para activarla:

1. Crea un proyecto en [Neon](https://neon.tech) (plan gratuito, sin tarjeta) y copia la cadena de conexión.
2. En el repositorio, *Settings → Secrets and variables → Actions*: añade el secreto `DATABASE_URL` y la variable `COLLECT_ENABLED` con el valor `true`. Con eso corren también, los lunes, las capas de «Cerca de ti», los presupuestos y el bus metropolitano ([`weekly.yml`](.github/workflows/weekly.yml)), y cada mes las cuentas de los ayuntamientos ([`accounts.yml`](.github/workflows/accounts.yml)). La primera vez, lanza este último a mano (*Actions → Council accounts → Run workflow*) con `years` = `all`: tarda alrededor de una hora.
3. El repositorio tiene que ser público para que los minutos de Actions sean ilimitados.

## Datos y licencia

Datos: © Ayuntamiento de Málaga, [datosabiertos.malaga.eu](https://datosabiertos.malaga.eu), bajo licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). Cuentas de los ayuntamientos: Ministerio de Hacienda, [CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL). Cercanías: Renfe, [data.renfe.com](https://data.renfe.com/), con licencia CC BY 4.0. Bus metropolitano: información proporcionada por el [Portal de Datos Abiertos de la Red de Consorcios de Transporte de Andalucía](https://api.ctan.es/). Cruceros: [previsión de cruceros](https://www.puertomalaga.com/es/prevision-cruceros/) de la Autoridad Portuaria de Málaga.

Código: [MIT](LICENSE).
