"""Parsing the city's files, with real copies taken on 2026-12-08."""

from datetime import datetime
from pathlib import Path

from movilidad import sources

DATA = Path(__file__).parent / "data"


def read(name: str) -> str:
    return (DATA / name).read_text(encoding="utf-8")


def test_reads_every_car_park_in_the_occupancy_file() -> None:
    parsed = sources.parse_car_parks(read("ocupappublicosmun.csv"))
    assert parsed.skipped == 0
    assert len(parsed.rows) == 12
    assert sources.Occupancy("AL", 91) in parsed.rows


def test_skips_rows_it_cannot_trust() -> None:
    text = "dato,id,libres\nOCUPACION,AL,91\nOCUPACION,MA,-1\nOCUPACION,,4\nOCUPACION,CA,n/a\n"
    parsed = sources.parse_car_parks(text)
    assert parsed.rows == [sources.Occupancy("AL", 91)]
    assert parsed.skipped == 3


def test_the_catalogue_gives_names_places_and_tidy_addresses() -> None:
    catalogue = {c.code: c for c in sources.parse_catalogue(read("catalogo.csv"))}
    assert len(catalogue) == 10
    cervantes = catalogue["CE"]
    assert cervantes.name == "Cervantes"
    assert cervantes.address == "Calle Cervantes, Málaga"
    assert cervantes.latitude == 36.7208633

    assert catalogue["CY"].name


def test_not_every_car_park_with_readings_is_in_the_catalogue() -> None:
    read_codes = {r.code for r in sources.parse_car_parks(read("ocupappublicosmun.csv")).rows}
    listed = {c.code for c in sources.parse_catalogue(read("catalogo.csv"))}
    assert read_codes - listed == {"SA", "CR"}


def test_reads_bus_positions_in_malaga_time() -> None:
    parsed = sources.parse_buses(read("lineasyubicaciones.csv"))
    assert parsed.skipped == 0
    first = parsed.rows[0]
    assert (first.bus, first.line, first.direction, first.last_stop) == ("646", "1", 1, "312")
    assert first.observed_at == datetime(2026, 12, 8, 12, 45, 7, tzinfo=sources.MADRID)
    assert first.observed_at.utcoffset().total_seconds() == 3600  # type: ignore[union-attr]


def test_line_codes_lose_the_float_but_keep_letters() -> None:
    header = '"codBus","codLinea","sentido","lon","lat","codParIni","last_update"\n'
    rows = (
        '"1","C1","2","-4.42","36.72","10","2026-12-08 12:45:07"\n'
        '"2","1.0","1","0","0","10","2026-12-08 12:45:07"\n'
    )
    parsed = sources.parse_buses(header + rows)
    assert [p.line for p in parsed.rows] == ["C1"]
    assert parsed.skipped == 1  # (0, 0) is in the sea off Africa, not in Málaga
