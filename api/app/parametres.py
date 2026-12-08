"""Paramètres communs à plusieurs routes : source des données et période."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import Query

Source = Annotated[
    Literal["synthetic", "opensky"],
    Query(description="synthetic : jeu de démonstration fictif ; opensky : données réelles collectées"),
]


def utc(valeur: datetime | None) -> datetime | None:
    """Une date sans fuseau est lue comme UTC ; toutes les dates sortent en UTC."""
    if valeur is None:
        return None
    if valeur.tzinfo is None:
        return valeur.replace(tzinfo=timezone.utc)
    return valeur.astimezone(timezone.utc)


def iso(valeur: datetime | None) -> str | None:
    return valeur.isoformat().replace("+00:00", "Z") if valeur else None


class Periode:
    """Période facultative : début inclus, fin exclue, en ISO 8601 (UTC)."""

    def __init__(
        self,
        start: Annotated[datetime | None, Query(description="Début inclus, ex. 2026-11-20T10:00:00Z")] = None,
        end: Annotated[datetime | None, Query(description="Fin exclue, ex. 2026-11-20T10:30:00Z")] = None,
    ):
        self.start, self.end = utc(start), utc(end)

    def en_json(self):
        return {"start": iso(self.start), "end": iso(self.end)}
