"""Replace a layer with what the city publishes now.

A layer that fails to download or comes back empty is left as it was: a bad
day on the portal must not wipe the map.
"""

import logging
from dataclasses import dataclass

import httpx
from django.db import transaction

from movilidad.sources import SourceError, client, download

from .models import Place
from .sources import LAYERS, Parsed

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LayerImport:
    layer: str
    ok: bool
    stored: int = 0
    removed: int = 0
    skipped: int = 0
    error: str = ""


def import_layer(layer: str, http: httpx.Client | None = None) -> LayerImport:
    source = LAYERS[layer]
    try:
        with http or client() as c:
            parsed: Parsed = source.parse(download(c, source.url).text)
    except (SourceError, ValueError) as error:  # ValueError: a file that is not JSON
        result = LayerImport(layer, ok=False, error=str(error))
        log.warning("import %s failed: %s", layer, error)
        return result
    if not parsed.rows:
        log.warning("import %s: empty file, layer kept", layer)
        return LayerImport(layer, ok=False, skipped=parsed.skipped, error="empty file")

    with transaction.atomic():
        Place.objects.bulk_create(
            [
                Place(
                    layer=layer,
                    source_id=row.source_id,
                    name=row.name[:200],
                    detail=row.detail[:300],
                    address=row.address[:200],
                    hours=row.hours[:200],
                    latitude=row.latitude,
                    longitude=row.longitude,
                    extra=row.extra,
                )
                for row in parsed.rows
            ],
            update_conflicts=True,
            unique_fields=["layer", "source_id"],
            update_fields=[
                "name",
                "detail",
                "address",
                "hours",
                "latitude",
                "longitude",
                "extra",
                "updated_at",
            ],
        )
        removed, _ = (
            Place.objects.filter(layer=layer)
            .exclude(source_id__in=[row.source_id for row in parsed.rows])
            .delete()
        )
    result = LayerImport(
        layer, ok=True, stored=len(parsed.rows), removed=removed, skipped=parsed.skipped
    )
    log.info("import %s: %s", layer, result)
    return result
