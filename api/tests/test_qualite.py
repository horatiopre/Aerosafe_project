"""Exigences de qualité : réactivité et service de l'interface."""
import time


def test_fiche_et_trajectoire_en_moins_de_3_secondes(client, utilisateur):
    """Cible du cahier des charges : moins de 3 s sur un jeu local d'au moins 1 000 observations.

    Le jeu étalon en contient 2 059. On mesure le parcours fiche + trajectoire + courbes.
    """
    durees = []
    for _ in range(5):
        debut = time.perf_counter()
        for route in ("", "/trajectory", "/stats"):
            assert client.get("/api/aircraft/e00001" + route, params={"source": "synthetic"},
                              headers=utilisateur).status_code == 200
        durees.append(time.perf_counter() - debut)
    assert max(durees) < 3, durees


def test_l_interface_est_servie_a_la_racine(client):
    page = client.get("/")
    assert page.status_code == 200 and "AeroSafe" in page.text
    assert client.get("/js/app.js").status_code == 200


def test_la_documentation_interactive_est_disponible(client):
    assert client.get("/api/docs").status_code == 200
    routes = client.get("/api/openapi.json").json()["paths"]
    assert "/api/aircraft/{icao24}/trajectory" in routes
