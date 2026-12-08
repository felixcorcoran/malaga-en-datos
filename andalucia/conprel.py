"""Settled accounts (liquidaciones) and initial budgets of every local council, from CONPREL.

The Ministry of Finance (Secretaría General de Financiación Autonómica y Local)
publishes one Microsoft Access database per year with the budget and the
settled accounts of every local entity in Spain:
https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL

The tables used here, as the methodology describes them:
- tb_CCAA: autonomous community code and name. Andalucía is "01".
- tb_Provincias: province code, name and autonomous community (CCAA).
- tb_inventario: one row per entity and dependent body. ``codbdgel`` is
  PPMMMXXNNN: province, municipality (together the INE code), entity type
  ("AA" is a town council) and an ordinal. The row whose ``idente`` equals its
  ``id`` is the council itself; ``poblacion`` is its registered population.
- tb_economica_cons: the council consolidated with its autonomous bodies, by
  economic code. ``imported`` is the final budget (créditos definitivos or
  previsiones definitivas) and ``importer`` what was actually committed
  (obligaciones reconocidas) or earned (derechos reconocidos).
- tb_remanente: the treasury position of each entity at year end, by code:
  "0" is the remanente de tesorería para gastos generales (what is left to
  spend freely), "011" the cash in hand. Read for the council itself only.
- tb_funcional_cons: committed spending by programme (``cdfgr``) and chapter
  (``cdcta``). The first two digits of a programme are its policy.

The initial budgets (presupuestos) come in a database of their own, with the
same tables but a single amount column, ``importe``: what the council approved
at the start of the year.

Codes come at every level (chapter "1", article "12", ...), so totals are read
from one level only, never summed across levels. Parsing is pure: it takes
the rows that ``mdb-export`` prints, as dictionaries.
"""

import csv
import io
import subprocess
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

BASE = "https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL"
ANDALUCIA = "01"
TOWN_COUNCIL = "AA"
SURPLUS = "0"
CASH = "011"
# From 2014 every council, however small, reports at full detail.
FIRST_YEAR = 2014
SETTLED = "Liquidaciones"
INITIAL = "Presupuestos"

Row = dict[str, str]


def file_url(year: int, data: str = SETTLED) -> str:
    return (
        f"{BASE}/Consulta/DescargaFichero"
        f"?CCAA=&TipoDato={data}&Ejercicio={year}&TipoPublicacion=Access"
    )


def exists_url() -> str:
    return f"{BASE}/Consulta/ExisteFichero"


def exists_form(year: int, data: str = SETTLED) -> dict[str, str]:
    return {
        "CCAA": "",
        "TipoDato": data,
        "Ejercicio": str(year),
        "TipoPublicacion": "Access",
    }


@dataclass(frozen=True)
class Region:
    code: str
    name: str


@dataclass(frozen=True)
class Province:
    code: str
    name: str
    region: str


@dataclass(frozen=True)
class Council:
    source_id: str
    code: str  # INE municipality code, 5 digits
    name: str
    population: int


@dataclass(frozen=True)
class Figure:
    planned: Decimal | None
    executed: Decimal


@dataclass
class Accounts:
    council: Council
    # (kind, chapter) -> Figure; kind "G" spending, "I" income
    chapters: dict[tuple[str, str], Figure] = field(default_factory=dict)
    # policy (two digits) -> committed spending
    policies: dict[str, Decimal] = field(default_factory=dict)


@dataclass
class Budget:
    """What a council approved to spend and expected to earn at the start of a year."""

    council: Council
    # (kind, chapter) -> amount
    chapters: dict[tuple[str, str], Decimal] = field(default_factory=dict)
    # policy (two digits) -> amount
    policies: dict[str, Decimal] = field(default_factory=dict)


def tidy_name(name: str) -> str:
    """ "Ejido (El)" -> "El Ejido"; "Línea de la Concepción (La)" -> "La Línea de la Concepción"."""
    name = " ".join(name.split())
    if name.endswith(")") and " (" in name:
        base, article = name[:-1].rsplit(" (", 1)
        if len(article.split()) == 1:
            return f"{article} {base}"
    return name


def tidy_province(name: str) -> str:
    """ "Cádiz      " -> "Cádiz"; "Coruña, A" -> "A Coruña"; "Alicante / Alacant" stays."""
    name = " ".join(name.split())
    if ", " in name:
        base, article = name.rsplit(", ", 1)
        if len(article.split()) == 1:
            return f"{article} {base}"
    return name


def money(text: str) -> Decimal:
    try:
        return Decimal(text.strip() or "0")
    except InvalidOperation as error:
        raise ValueError(text) from error


def read_regions(rows: Iterable[Row]) -> list[Region]:
    """ "Cdad. Foral de Navarra" -> "Comunidad Foral de Navarra"."""
    return [
        Region(r["CCAA"].strip(), " ".join(r["Nombre"].split()).replace("Cdad. ", "Comunidad "))
        for r in rows
    ]


def read_provinces(rows: Iterable[Row]) -> list[Province]:
    return [
        Province(r["Provincia"].strip(), tidy_province(r["Nombre"]), r["CCAA"].strip())
        for r in rows
    ]


def read_councils(rows: Iterable[Row], provinces: Iterable[str]) -> dict[str, Council]:
    """The town councils in those provinces, keyed by the file's own id."""
    wanted = set(provinces)
    councils = {}
    for r in rows:
        code = r["codbdgel"].strip()
        if (
            r["idente"] != r["id"]
            or code[:2] not in wanted
            or code[5:7] != TOWN_COUNCIL
            or len(code) != 10
        ):
            continue
        population = int(float(r["poblacion"] or 0))
        councils[r["id"]] = Council(r["id"], code[:5], tidy_name(r["nombreppal"]), population)
    return councils


def read_accounts(
    councils: dict[str, Council], economic: Iterable[Row], functional: Iterable[Row]
) -> list[Accounts]:
    found: dict[str, Accounts] = {}

    def accounts(source_id: str) -> Accounts:
        if source_id not in found:
            found[source_id] = Accounts(councils[source_id])
        return found[source_id]

    for r in economic:
        if r["id"] not in councils:
            continue
        chapter = r["cdcta"].strip()
        kind = r["tipreig"].strip()
        if len(chapter) != 1 or kind not in {"G", "I"}:
            continue
        accounts(r["id"]).chapters[(kind, chapter)] = Figure(
            planned=money(r["imported"]), executed=money(r["importer"])
        )

    for source_id, policies in _policies(councils, functional).items():
        accounts(source_id).policies = policies

    # A council that reported nothing has no accounts this year.
    return [a for a in found.values() if a.chapters]


def read_budgets(
    councils: dict[str, Council], economic: Iterable[Row], functional: Iterable[Row]
) -> list[Budget]:
    found: dict[str, Budget] = {}
    for r in economic:
        chapter = r["cdcta"].strip()
        kind = r["tipreig"].strip()
        if r["id"] not in councils or len(chapter) != 1 or kind not in {"G", "I"}:
            continue
        budget = found.setdefault(r["id"], Budget(councils[r["id"]]))
        budget.chapters[(kind, chapter)] = money(r["importe"])
    for source_id, policies in _policies(councils, functional).items():
        if source_id in found:
            found[source_id].policies = policies
    return [b for b in found.values() if b.chapters]


def _policies(
    councils: dict[str, Council], functional: Iterable[Row]
) -> dict[str, dict[str, Decimal]]:
    """Amount per policy and council, from the programme by chapter table."""
    found: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for r in functional:
        if r["id"] not in councils:
            continue
        # One chapter at a time, at policy level: no amount counted twice.
        if len(r["cdcta"].strip()) != 1 or len(r["cdfgr"].strip()) != 2:
            continue
        found[r["id"]][r["cdfgr"].strip()] += money(r["importe"])
    return {source_id: dict(policies) for source_id, policies in found.items()}


@dataclass(frozen=True)
class Treasury:
    surplus: Decimal | None  # remanente de tesorería para gastos generales
    cash: Decimal | None  # fondos líquidos


def read_treasury(councils: dict[str, Council], rows: Iterable[Row]) -> dict[str, Treasury]:
    """Year-end treasury of each council itself, without its bodies."""
    found: dict[str, dict[str, Decimal]] = defaultdict(dict)
    for r in rows:
        code = r["cdrmte"].strip()
        if r["id"] in councils and r["idente"] == r["id"] and code in {SURPLUS, CASH}:
            found[r["id"]][code] = money(r["importe"])
    return {
        source_id: Treasury(codes.get(SURPLUS), codes.get(CASH))
        for source_id, codes in found.items()
    }


def unzip_database(archive: Path, into: Path) -> Path:
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".accdb", ".mdb"))]
        if len(names) != 1:
            raise ValueError(f"expected one Access database in the archive, found {names}")
        # Extract under a fixed name: never trust a path from the archive.
        target = into / "conprel.accdb"
        with z.open(names[0]) as source, target.open("wb") as out:
            while chunk := source.read(1 << 20):
                out.write(chunk)
        return target


class MissingTableError(LookupError):
    """The file has no such table: Presupuestos 2018 comes without tb_Provincias."""


def export_table(database: Path, table: str) -> Iterator[Row]:
    """Stream a table with mdb-export (package mdbtools), row by row."""
    with subprocess.Popen(
        ["mdb-export", str(database), table],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        assert process.stdout is not None
        yield from csv.DictReader(io.TextIOWrapper(process.stdout, encoding="utf-8"))
        problem = process.stderr.read().decode(errors="replace") if process.stderr else ""
        if process.wait() != 0:
            if "does not exist" in problem:
                raise MissingTableError(table)
            raise RuntimeError(f"mdb-export {table} failed: {problem.strip()}")
