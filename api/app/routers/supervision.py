"""F06 à F08 — Alertes, tableau de bord et règles. Tout est réservé au Superviseur."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from aerosafe import storage
from app.db import connexion
from app.parametres import Periode, Source
from app.security import superviseur
from regles import depot, moteur

# La dépendance est posée sur le routeur : aucune route de ce fichier ne peut l'oublier.
router = APIRouter(tags=["Supervision"], dependencies=[Depends(superviseur)])
CodeRegle = Literal["R1", "R2", "R3", "R4", "R5"]


@router.get("/alerts", summary="F07 — Alertes filtrées par période, aéronef et règle")
def alertes(source: Source = "opensky", periode: Periode = Depends(),
            icao24: Annotated[str | None, Query(description="Identifiant ICAO24 exact")] = None,
            rule: CodeRegle | None = None,
            limit: Annotated[int, Query(ge=1, le=500)] = 50, offset: Annotated[int, Query(ge=0)] = 0,
            conn=Depends(connexion)):
    total, lignes = depot.lister_alertes(conn, source, periode.start, periode.end,
                                         icao24 or None, rule, limit, offset)
    return {"source": source, **periode.en_json(), "total": total, "alerts": lignes,
            "message": None if total else "Aucune alerte ne correspond à ces filtres."}


@router.get("/alerts/{identifiant}", summary="F07 — Détail d'une alerte et observations à l'origine")
def alerte(identifiant: int, conn=Depends(connexion)):
    detail = depot.detail_alerte(conn, identifiant)
    if detail is None:
        raise HTTPException(404, f"Alerte {identifiant} introuvable.")
    return detail


@router.get("/dashboard", summary="F07 — Synthèse de supervision")
def tableau_de_bord(source: Source = "opensky", periode: Periode = Depends(), conn=Depends(connexion)):
    etat = storage.freshness(conn, source)
    return {"source": source, **periode.en_json(),
            "tracked_aircraft": etat["aircraft_count"], "observation_count": etat["observation_count"],
            **depot.tableau_de_bord(conn, source, periode.start, periode.end)}


@router.get("/rules", summary="F08 — Règles R1 à R5 et leurs seuils")
def regles(conn=Depends(connexion)):
    return depot.lire_regles(conn)


class NouveauSeuil(BaseModel):
    threshold: float = Field(gt=0, lt=1e9, description="Nouveau seuil, dans l'unité de la règle")


@router.patch("/rules/{code}", summary="F08 — Modifier le seuil d'une règle")
def modifier_regle(code: CodeRegle, corps: NouveauSeuil, conn=Depends(connexion)):
    return depot.modifier_seuil(conn, code, corps.threshold)


@router.post("/rules/evaluate", summary="F06 — Relancer le moteur de règles sur une source")
def evaluer(source: Source = "opensky", conn=Depends(connexion)):
    return moteur.evaluer(conn, source)
