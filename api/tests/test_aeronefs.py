"""F02 à F05 — Recherche, fiche, observations, trajectoire, statistiques."""
S = {"source": "synthetic"}


def test_recherche_par_identifiant_et_par_indicatif(client, utilisateur):
    par_id = client.get("/api/aircraft/search", params={"q": "E00008", **S}, headers=utilisateur).json()
    assert [a["icao24"] for a in par_id["results"]] == ["e00008"] and par_id["message"] is None
    par_indicatif = client.get("/api/aircraft/search", params={"q": "norm", **S}, headers=utilisateur).json()
    assert {a["callsign"] for a in par_indicatif["results"]} == {"NORM01", "NORM02"}


def test_recherche_sans_resultat_expliquee(client, utilisateur):
    reponse = client.get("/api/aircraft/search", params={"q": "zzz", **S}, headers=utilisateur)
    assert reponse.status_code == 200
    assert reponse.json()["results"] == [] and "Aucun aéronef" in reponse.json()["message"]


def test_recherche_vide_refusee(client, utilisateur):
    assert client.get("/api/aircraft/search", params={"q": "", **S}, headers=utilisateur).status_code == 422
    assert client.get("/api/aircraft/search", params={"q": "   ", **S}, headers=utilisateur).status_code == 422


def test_fiche_et_aeronef_inconnu(client, utilisateur):
    fiche = client.get("/api/aircraft/e00001", params=S, headers=utilisateur).json()
    assert (fiche["callsign"], fiche["observation_count"]) == ("NORM01", 181)
    assert fiche["first_seen"] == "2026-11-20T10:00:01Z" and fiche["last_seen"] == "2026-11-20T10:30:01Z"
    inconnu = client.get("/api/aircraft/ffffff", params=S, headers=utilisateur)
    assert inconnu.status_code == 404 and "introuvable" in inconnu.json()["detail"]
    # Même aéronef, autre source : il n'y existe pas.
    assert client.get("/api/aircraft/e00001", params={"source": "opensky"}, headers=utilisateur).status_code == 404


def test_identifiant_ou_source_invalide(client, utilisateur):
    assert client.get("/api/aircraft/pas-un-icao", params=S, headers=utilisateur).status_code == 422
    assert client.get("/api/aircraft/e00001", params={"source": "autre"}, headers=utilisateur).status_code == 422


def test_vue_d_ensemble(client, utilisateur):
    corps = client.get("/api/aircraft", params=S, headers=utilisateur).json()
    # 12 aéronefs dans le jeu étalon, dont un sans aucune position valide.
    assert len(corps["aircraft"]) == 11
    assert all(a["latitude_deg"] is not None for a in corps["aircraft"])
    vide = client.get("/api/aircraft", params={"source": "opensky"}, headers=utilisateur).json()
    assert vide["aircraft"] == [] and vide["message"]


def test_observations_gardent_les_valeurs_absentes(client, utilisateur):
    corps = client.get("/api/aircraft/e00002/observations", params=S, headers=utilisateur).json()
    assert len(corps["observations"]) == 181
    absentes = [o for o in corps["observations"] if o["baro_altitude_m"] is None]
    assert len(absentes) == 3                      # null dans le JSON, jamais 0
    assert all(o["baro_altitude_m"] != 0 for o in corps["observations"])
    contacts = [o["last_contact"] for o in corps["observations"]]
    assert contacts == sorted(contacts)


def test_observations_sur_une_periode(client, utilisateur):
    periode = {"start": "2026-11-20T10:10:00Z", "end": "2026-11-20T10:11:00Z", **S}
    corps = client.get("/api/aircraft/e00001/observations", params=periode, headers=utilisateur).json()
    assert len(corps["observations"]) == 6
    assert corps["start"] == "2026-11-20T10:10:00Z"
    # Une heure donnée avec un autre fuseau désigne le même instant.
    decale = {"start": "2026-11-20T11:10:00+01:00", "end": "2026-11-20T11:11:00+01:00", **S}
    assert client.get("/api/aircraft/e00001/observations", params=decale, headers=utilisateur).json()["observations"] == corps["observations"]


def test_periode_sans_observation_expliquee(client, utilisateur):
    periode = {"start": "2027-01-01T00:00:00Z", "end": "2027-01-02T00:00:00Z", **S}
    for route in ("observations", "trajectory", "stats"):
        reponse = client.get("/api/aircraft/e00001/" + route, params=periode, headers=utilisateur)
        assert reponse.status_code == 200 and reponse.json()["message"], route


def test_periode_invalide(client, utilisateur):
    inverse = {"start": "2026-11-20T11:00:00Z", "end": "2026-11-20T10:00:00Z", **S}
    reponse = client.get("/api/aircraft/e00001/trajectory", params=inverse, headers=utilisateur)
    assert reponse.status_code == 422 and "précéder" in reponse.json()["detail"]
    assert client.get("/api/aircraft/e00001/trajectory", params={"start": "hier", **S}, headers=utilisateur).status_code == 422


def test_trajectoire_triee_et_positions_valides_seulement(client, utilisateur):
    corps = client.get("/api/aircraft/e00005/trajectory", params=S, headers=utilisateur).json()
    instants = [p["position_time"] for p in corps["points"]]
    assert instants == sorted(instants) and len(instants) == 121      # positions jusqu'à 10:20:00
    assert corps["excluded_observations"] == 60                       # états sans position ensuite
    assert all(p["latitude_deg"] is not None and p["longitude_deg"] is not None for p in corps["points"])


def test_trajectoire_d_un_aeronef_sans_position(client, utilisateur):
    corps = client.get("/api/aircraft/e00007/trajectory", params=S, headers=utilisateur).json()
    assert corps["points"] == [] and corps["excluded_observations"] == 181 and corps["message"]


def test_statistiques(client, utilisateur):
    corps = client.get("/api/aircraft/e00002/stats", params=S, headers=utilisateur).json()
    assert corps["observation_count"] == 181
    assert corps["altitude"] == {"unit": "m", "min": 3000, "max": 4800, "mean": corps["altitude"]["mean"], "missing": 3}
    assert corps["velocity"]["min"] == corps["velocity"]["max"] == 180
    assert len(corps["series"]) == 181
    assert sum(1 for p in corps["series"] if p["baro_altitude_m"] is None) == 3


def test_alertes_des_courbes_reservees_au_superviseur(client, utilisateur, superviseur):
    route = "/api/aircraft/e0000c/stats"
    assert client.get(route, params=S, headers=utilisateur).json()["alerts"] == []
    alertes = client.get(route, params=S, headers=superviseur).json()["alerts"]
    assert [a["rule_code"] for a in alertes] == ["R3", "R4", "R5"]


def test_etat_des_donnees(client, utilisateur):
    etat = client.get("/api/status", params=S, headers=utilisateur).json()
    assert etat["mode"] == "demonstration" and etat["observation_count"] == 2059
    assert etat["last_contact"] == "2026-11-20T10:30:01Z"
    vide = client.get("/api/status", params={"source": "opensky"}, headers=utilisateur).json()
    assert vide["mode"] == "vide" and vide["observations_by_source"] == {"synthetic": 2059, "opensky": 0}
