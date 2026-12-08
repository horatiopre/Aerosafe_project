"""F02 à F05 — Recherche, fiche, observations, trajectoire et statistiques d'un aéronef."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from aerosafe import storage
from app.db import connexion
from app.parametres import Periode, Source
from app.security import connecte
from regles import depot

router = APIRouter(prefix="/aircraft", tags=["Aéronefs"])


def fiche_ou_404(conn, icao24, source):
    fiche = storage.aircraft(conn, icao24, source)
    if fiche is None:
        raise HTTPException(404, f"Aéronef {icao24.strip().lower()} introuvable dans cette source.")
    return fiche


@router.get("", summary="Dernière position de chaque aéronef (vue d'ensemble de la carte)")
def vue_ensemble(source: Source = "opensky", limit: Annotated[int, Query(ge=1, le=5000)] = 2000,
                 conn=Depends(connexion), user: dict = Depends(connecte)):
    aeronefs = storage.latest_positions(conn, source, limit)
    return {"source": source, "aircraft": aeronefs,
            "message": None if aeronefs else "Aucune position enregistrée pour cette source."}


@router.get("/search", summary="F02 — Rechercher par identifiant ICAO24 ou par indicatif")
def rechercher(q: Annotated[str, Query(min_length=1, max_length=16, description="Début de l'ICAO24 ou de l'indicatif")],
               source: Source = "opensky", limit: Annotated[int, Query(ge=1, le=100)] = 20,
               conn=Depends(connexion), user: dict = Depends(connecte)):
    resultats = storage.search_aircraft(conn, q, source, limit)
    return {"query": q.strip(), "source": source, "results": resultats,
            "message": None if resultats else f"Aucun aéronef ne correspond à « {q.strip()} »."}


@router.get("/{icao24}", summary="F02 — Fiche d'un aéronef")
def fiche(icao24: str, source: Source = "opensky",
          conn=Depends(connexion), user: dict = Depends(connecte)):
    return {"source": source, **fiche_ou_404(conn, icao24, source)}


@router.get("/{icao24}/observations", summary="F03 — Observations sur une période")
def observations(icao24: str, source: Source = "opensky", periode: Periode = Depends(),
                 conn=Depends(connexion), user: dict = Depends(connecte)):
    fiche_ou_404(conn, icao24, source)
    lignes = storage.observations(conn, icao24, source, periode.start, periode.end)
    return {"icao24": icao24.strip().lower(), "source": source, **periode.en_json(), "observations": lignes,
            "message": None if lignes else "Aucune observation pour cet aéronef sur la période choisie."}


@router.get("/{icao24}/trajectory", summary="F04 — Trajectoire : positions valides triées dans le temps")
def trajectoire(icao24: str, source: Source = "opensky", periode: Periode = Depends(),
                conn=Depends(connexion), user: dict = Depends(connecte)):
    fiche_ou_404(conn, icao24, source)
    points = storage.trajectory(conn, icao24, source, periode.start, periode.end)
    lignes = storage.observations(conn, icao24, source, periode.start, periode.end)
    sans_position = sum(1 for ligne in lignes if ligne["position_time"] is None or ligne["latitude_deg"] is None)
    return {"icao24": icao24.strip().lower(), "source": source, **periode.en_json(), "points": points,
            "excluded_observations": sans_position,
            "message": None if points else "Aucune position valide pour cet aéronef sur la période choisie."}


@router.get("/{icao24}/stats", summary="F05 — Statistiques et séries pour les courbes")
def statistiques(icao24: str, source: Source = "opensky", periode: Periode = Depends(),
                 conn=Depends(connexion), user: dict = Depends(connecte)):
    fiche_ou_404(conn, icao24, source)
    stats = storage.statistics(conn, icao24, source, periode.start, periode.end)
    points = storage.trajectory(conn, icao24, source, periode.start, periode.end)
    alertes = []
    # Les alertes sont réservées au Superviseur : un Utilisateur reçoit une liste vide.
    if user["role"] == "superviseur":
        _, lignes = depot.lister_alertes(conn, source, periode.start, periode.end, icao24=icao24, limit=500)
        alertes = [{cle: ligne[cle] for cle in ("id", "rule_code", "triggered_at", "message")}
                   for ligne in reversed(lignes)]
    return {
        "icao24": icao24.strip().lower(), "source": source, **periode.en_json(),
        "observation_count": stats["observation_count"],
        "altitude": {"unit": "m", "min": stats["altitude_min"], "max": stats["altitude_max"],
                     "mean": stats["altitude_mean"], "missing": stats["altitude_missing"]},
        "velocity": {"unit": "m/s", "min": stats["velocity_min"], "max": stats["velocity_max"],
                     "mean": stats["velocity_mean"], "missing": stats["velocity_missing"]},
        "series": [{"time": point["position_time"], "baro_altitude_m": point["baro_altitude_m"],
                    "velocity_mps": point["velocity_mps"]} for point in points],
        "alerts": alertes,
        "message": None if stats["observation_count"] else "Aucune observation pour cet aéronef sur la période choisie.",
    }
