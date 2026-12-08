"""Exigence « Contrôle des accès » : la matrice des droits, route par route.

Un Utilisateur ne peut pas appeler une fonction du Superviseur, même en
s'adressant directement à l'API sans passer par l'interface.
"""
import pytest

ROUTES_CONNECTE = [
    "/api/auth/me",
    "/api/status?source=synthetic",
    "/api/aircraft?source=synthetic",
    "/api/aircraft/search?q=norm&source=synthetic",
    "/api/aircraft/e00001?source=synthetic",
    "/api/aircraft/e00001/observations?source=synthetic",
    "/api/aircraft/e00001/trajectory?source=synthetic",
    "/api/aircraft/e00001/stats?source=synthetic",
]
ROUTES_SUPERVISEUR = [
    ("GET", "/api/alerts?source=synthetic", None),
    ("GET", "/api/alerts/1", None),
    ("GET", "/api/dashboard?source=synthetic", None),
    ("GET", "/api/rules", None),
    ("PATCH", "/api/rules/R1", {"threshold": 300}),
    ("POST", "/api/rules/evaluate?source=synthetic", None),
]


@pytest.mark.parametrize("route", ROUTES_CONNECTE)
def test_route_de_consultation(client, utilisateur, superviseur, route):
    assert client.get(route).status_code == 401
    assert client.get(route, headers=utilisateur).status_code == 200
    assert client.get(route, headers=superviseur).status_code == 200


@pytest.mark.parametrize("methode,route,corps", ROUTES_SUPERVISEUR)
def test_route_de_supervision_refusee_sans_le_role(client, utilisateur, methode, route, corps):
    assert client.request(methode, route, json=corps).status_code == 401
    refus = client.request(methode, route, json=corps, headers=utilisateur)
    assert refus.status_code == 403
    assert refus.json() == {"detail": "Accès non autorisé pour ce profil"}


@pytest.mark.parametrize("methode,route,corps", [r for r in ROUTES_SUPERVISEUR if r[0] == "GET" and "alerts/1" not in r[1]])
def test_route_de_supervision_ouverte_au_superviseur(client, superviseur, methode, route, corps):
    assert client.request(methode, route, headers=superviseur).status_code == 200


def test_toutes_les_routes_de_l_api_sont_dans_la_matrice(client):
    """Garde-fou : une route ajoutée sans test d'accès fait échouer ce test."""
    testees = {r.split("?")[0] for r in ROUTES_CONNECTE} | {r[1].split("?")[0] for r in ROUTES_SUPERVISEUR}
    publiques = {"/api/health", "/api/auth/login"}
    for chemin in client.get("/api/openapi.json").json()["paths"]:
        exemple = chemin.replace("{icao24}", "e00001").replace("{identifiant}", "1").replace("{code}", "R1")
        assert exemple in testees | publiques, f"Route sans test d'accès : {chemin}"
