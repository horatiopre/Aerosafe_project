"""État du service et fraîcheur des données."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from aerosafe import storage
from app.db import connexion
from app.parametres import Source
from app.security import connecte

router = APIRouter(tags=["Système"])
# Au-delà de ce délai sans collecte en direct, les données sont dites « enregistrées ».
DIRECT_MAX_S = 300


@router.get("/health", summary="Le service répond-il ?")
def health():
    return {"status": "ok"}


@router.get("/status", summary="Mode et fraîcheur des données")
def status(source: Source = "opensky", conn=Depends(connexion), user: dict = Depends(connecte)):
    etat = storage.freshness(conn, source)
    volumes = {nom: storage.freshness(conn, nom)["observation_count"] for nom in storage.SOURCES}
    age = None
    if etat["last_collected_at"]:
        collecte = datetime.fromisoformat(etat["last_collected_at"].replace("Z", "+00:00"))
        age = max(0, int((datetime.now(timezone.utc) - collecte).total_seconds()))
    if not etat["observation_count"]:
        mode, message = "vide", "Aucune donnée enregistrée pour cette source."
    elif source == "synthetic":
        mode, message = "demonstration", "Jeu de démonstration : données fictives, rejouables sans connexion."
    elif etat["last_ingest_mode"] == "live" and age is not None and age <= DIRECT_MAX_S:
        mode, message = "direct", "Collecte OpenSky active."
    else:
        mode, message = "local", "Données enregistrées : aucune collecte en direct en cours."
    return {"source": source, "mode": mode, "message": message, "data_age_s": age,
            "observations_by_source": volumes, **etat}
