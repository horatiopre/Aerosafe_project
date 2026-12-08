"""Application FastAPI d'AeroSafe (Lot 2).

L'API est servie sous /api (documentation interactive : /api/docs) et l'interface
web statique sous /. Un seul serveur, une seule adresse : pas de configuration CORS.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from aerosafe import storage
from app import comptes
from app.config import settings
from app.routers import aeronefs, auth, supervision, systeme

WEB = Path(__file__).resolve().parents[2] / "web"


@asynccontextmanager
async def demarrage(app: FastAPI):
    """Au démarrage : applique les migrations manquantes, puis crée les comptes de démo."""
    try:
        with storage.connect() as conn:
            storage.migrate(conn)
            if settings.comptes_demo:
                comptes.creer_comptes_demo(conn)
    except RuntimeError as exc:
        # L'API démarre quand même : /api/health répond et les routes renvoient 503.
        print("Base indisponible au démarrage :", exc, flush=True)
    yield


app = FastAPI(title="AeroSafe API", version="1.0.0", lifespan=demarrage,
              description="Surveillance et analyse de données aéronautiques — projet fil rouge IPSA.",
              docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")

api = APIRouter(prefix="/api")
for routeur in (auth.router, systeme.router, aeronefs.router, supervision.router):
    api.include_router(routeur)
app.include_router(api)


@app.exception_handler(ValueError)
async def parametre_invalide(request: Request, exc: ValueError):
    """Les contrôles des Lots 1 et 3 lèvent ValueError : identifiant, période ou seuil invalide."""
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(RuntimeError)
async def base_indisponible(request: Request, exc: RuntimeError):
    return JSONResponse(status_code=503, content={"detail": "Base de données indisponible. Réessayer dans un instant."})


# L'interface (Lots 4, 5 et 6) : fichiers statiques, montés en dernier pour ne pas masquer /api.
if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
