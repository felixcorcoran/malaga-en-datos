# Málaga en datos

Málaga City Council's open data, kept over time and explained.

The portal [datosabiertos.malaga.eu](https://datosabiertos.malaga.eu) publishes how the city is *right now*: free spaces in each municipal car park, where each EMT bus is. It keeps no past. This project collects it every 5 minutes, so it can answer what the portal cannot: when does the Cervantes car park fill up on a Saturday? How many line 1 buses are out at 8 in the morning?

[Español](README.md)

Live at **https://malagaendatos.felixcorcoran.es**.

| Home | A council's accounts |
|---|---|
| ![Home with free spaces and buses on the street](docs/capturas/portada.png) | ![Málaga's 2025 accounts against councils of its size](docs/capturas/ayuntamiento.png) |
| **Car parks** | **Councils of Spain** |
| ![Free spaces in each municipal car park, as a list and on a map](docs/capturas/aparcamientos.png) | ![Spending per person in each region](docs/capturas/municipios.png) |

**On a phone**<br><img src="docs/capturas/movil.png" alt="Málaga's page on a phone" width="260">

## Status

- **Collection:** car parks and buses, every 5 minutes, with every attempt recorded. Running since 8 December 2026.
- **Getting around (Moverse):** free spaces now in each car park, buses per line on a map, each day compared with a normal day of the same weekday, a forecast of free spaces for the next hours and how right it has been over the last two weeks.

- **Near you (Cerca de ti):** bus stops with their lines, defibrillators, bike parking, taxi ranks and municipal wifi within 800 m of your location, a neighbourhood or any point on the map.

- **Budgets (Presupuestos):** what the council plans to spend each year since 2011, by area and type of spending, where the money comes from and how it changes year on year.
- **Councils of Spain:** what every town council actually spent since 2014, per person, how much of its budget it got to spend, and how it compares with councils of a similar size in its region; Andalusian ones also by area and chapter. Its financial health (net savings, treasury surplus, loans taken and repaid). Also what each approved to spend at the start of the year, already with the 2026 budget, against what it ended up spending. Data from the Ministry of Finance (CONPREL).
- **Compare councils:** up to four Andalusian councils side by side, area by area, per person.
- **Downloads and status:** all the stored history as CSV (`/datos/`) and a page that says whether each source is up to date (`/estado/`). Amounts can be shown after inflation (INE's CPI).
- **Cercanías now:** where every Cercanías train in Málaga, Sevilla and Cádiz is and how late it runs, from Renfe's real-time data. The bus consortia publish timetables only, not positions.
- **Share images:** every council and car park has its own link preview with its main figure.
- **Cruise ships in port:** which ships call at Málaga in the coming weeks, day by day, with their capacity and times. Every call since 2023 is kept, to see over time whether cruise days show in the city centre.
- **RSS alerts:** new accounts and budgets, those of each council, and the days each car park fills up, with no accounts or emails.
- **Metropolitan buses (Bus metropolitano):** the lines and stops of Andalucía's nine metropolitan transport consortia, with their route, how many trips they run on a working day and what leaves each stop in the next hour.

Next:

- **Day to day**: the rest of the datasets worth showing.

## How it works

```
datosabiertos.malaga.eu ──(every 5 min)──▶ manage.py collect ──▶ Postgres
                                           (Celery beat locally,
                                            GitHub Actions in production)
```

- `movilidad/sources.py` reads the portal's CSV files. Parsing is pure and tested against real copies of the files.
- `movilidad/collect.py` stores the readings. Collecting the same file twice stores nothing new: each reading is unique by the time the council published it.
- Every attempt is kept in the `CollectionRun` table (stored, unchanged or failed), so gaps show.
- Raw bus positions are deleted after 30 days, to fit Neon's free plan.

More in [docs/diseno.md](docs/diseno.md) and the [decision records](docs/decisiones/) (in Spanish).

## Running locally

With Docker:

```sh
docker compose up --build
```

This starts the site on http://localhost:8000, Postgres with PostGIS (port 5433), Redis, a Celery worker and Celery beat, which collects every 5 minutes. The admin is at `/admin` (create a user with `docker compose exec web python manage.py createsuperuser`). The "Near you" layers load once a week; the first time, run `docker compose exec web python manage.py import_places`, and the same with `import_budgets`.

Without Docker, with [uv](https://docs.astral.sh/uv/) and your own Postgres:

```sh
cp .env.example .env
uv sync
uv run python manage.py migrate
uv run python manage.py collect            # car parks and buses
uv run python manage.py collect buses      # buses only
uv run python manage.py collect --prune    # and delete old positions
uv run python manage.py collect_cruises    # cruise calls this month and next (and, bit by bit, the history since 2023)
uv run python manage.py import_places      # "Near you" layers (once a week)
uv run python manage.py check_forecasts    # how right the car park forecast has been (once a week)
uv run python manage.py import_budgets     # budgets since 2011 (once a week)
uv run python manage.py import_prices      # INE's CPI, to show amounts after inflation (once a week)
uv run python manage.py import_transport   # metropolitan bus lines and stops (once a week)
uv run python manage.py import_accounts    # accounts and initial budgets of every council in Spain, last two years (needs mdbtools; --all for every year since 2014)
```

`collect` exits with an error if any source fails, so a scheduled job shows red.

## Tests

```sh
DJANGO_DEBUG=true uv run pytest
uv run ruff check && uv run ruff format --check && uv run mypy .
```

The tests use a fake server with copies of the real files; they never call the portal.

## Production

The site is published on [Vercel](https://vercel.com) ([decision 0007](docs/decisiones/0007-web-en-vercel.md)). To publish it: *Add New → Project*, import this repository, and add the variables `DJANGO_SECRET_KEY` (a long random string) and `DATABASE_URL` (the Neon connection **with** pooling). Vercel detects Django and does the rest.

With a custom domain (*Settings → Domains*), also add, for *Production* only, `DJANGO_ALLOWED_HOSTS` with the domain (`malagaendatos.felixcorcoran.es`) and `DJANGO_CSRF_TRUSTED_ORIGINS` with its address (`https://malagaendatos.felixcorcoran.es`), then redeploy. `.vercel.app` domains are accepted already.

Collection runs on GitHub Actions ([`collect.yml`](.github/workflows/collect.yml)) every 5 minutes and writes to Neon. To turn it on:

1. Create a [Neon](https://neon.tech) project (free plan, no card) and copy its connection string.
2. In the repository, *Settings → Secrets and variables → Actions*: add the `DATABASE_URL` secret and the `COLLECT_ENABLED` variable set to `true`. That also turns on, on Mondays, the "Near you" layers, the budgets and the metropolitan buses ([`weekly.yml`](.github/workflows/weekly.yml)), and every month the councils' accounts ([`accounts.yml`](.github/workflows/accounts.yml)). The first time, run that one by hand (*Actions → Council accounts → Run workflow*) with `years` set to `all`: it takes about an hour.
3. The repository must be public for unlimited Actions minutes.

## Data and licence

Data: © Ayuntamiento de Málaga, [datosabiertos.malaga.eu](https://datosabiertos.malaga.eu), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Councils' accounts: Ministry of Finance, [CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL). Cercanías: Renfe, [data.renfe.com](https://data.renfe.com/), under CC BY 4.0. Metropolitan buses: information provided by the [open data portal of the Red de Consorcios de Transporte de Andalucía](https://api.ctan.es/). Cruises: the Port of Málaga's [cruise forecast](https://www.puertomalaga.com/es/prevision-cruceros/).

Code: [MIT](LICENSE).
