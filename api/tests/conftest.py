"""Préparation commune des tests de l'API.

Les tests tournent sur PostgreSQL, dans un schéma temporaire créé pour l'occasion
puis supprimé : les vraies tables du projet ne sont jamais touchées. Le schéma
reçoit le jeu étalon, les alertes calculées par le moteur et deux comptes.
"""
import os
import uuid
from pathlib import Path

import pytest

# La configuration est lue à l'import de l'application : on la fixe avant.
os.environ.setdefault("SECRET_KEY", "cle-de-test-utilisee-uniquement-par-les-tests")
os.environ["COMPTES_DEMO"] = "false"

RACINE = Path(__file__).resolve().parents[2]
PG_REQUIS = pytest.mark.skipif(os.environ.get("AEROSAFE_INTEGRATION") != "1",
                               reason="PostgreSQL requis : définir AEROSAFE_INTEGRATION=1")


def pytest_collection_modifyitems(items):
    for item in items:
        if "api/tests" in item.nodeid.replace("\\", "/"):
            item.add_marker(PG_REQUIS)


@pytest.fixture(scope="session")
def base():
    """Schéma temporaire rempli avec le jeu étalon."""
    from psycopg import sql
    from aerosafe import storage
    from aerosafe.observations import load_file
    from app import comptes
    from regles import moteur

    schema = "aerosafe_test_" + uuid.uuid4().hex
    admin = storage.connect()
    admin.autocommit = True
    admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    os.environ["AEROSAFE_SCHEMA"] = schema        # toutes les connexions suivantes l'utilisent
    try:
        with storage.connect() as conn:
            storage.migrate(conn)
            storage.import_records(conn, load_file(RACINE / "data" / "jeu_etalon.jsonl"))
            moteur.evaluer(conn, "synthetic")
            comptes.creer(conn, "utilisateur", "utilisateur123", "utilisateur")
            comptes.creer(conn, "superviseur", "superviseur123", "superviseur")
        yield schema
    finally:
        os.environ.pop("AEROSAFE_SCHEMA", None)
        admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        admin.close()


@pytest.fixture(scope="session")
def client(base):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as client:
        yield client


def jeton(client, identifiant, mot_de_passe):
    reponse = client.post("/api/auth/login", data={"username": identifiant, "password": mot_de_passe})
    assert reponse.status_code == 200, reponse.text
    return {"Authorization": "Bearer " + reponse.json()["access_token"]}


@pytest.fixture(scope="session")
def utilisateur(client):
    return jeton(client, "utilisateur", "utilisateur123")


@pytest.fixture(scope="session")
def superviseur(client):
    return jeton(client, "superviseur", "superviseur123")
