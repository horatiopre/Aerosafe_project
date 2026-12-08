"""F06 à F08 — Alertes, tableau de bord, règles et modification des seuils."""
S = {"source": "synthetic"}


def test_liste_des_alertes(client, superviseur):
    corps = client.get("/api/alerts", params=S, headers=superviseur).json()
    assert corps["total"] == 9 and len(corps["alerts"]) == 9
    instants = [a["triggered_at"] for a in corps["alerts"]]
    assert instants == sorted(instants, reverse=True)
    assert {"id", "icao24", "callsign", "rule_code", "rule_version", "observed_value", "threshold", "unit", "message"} <= set(corps["alerts"][0])


def test_filtres_des_alertes(client, superviseur):
    def total(**filtres):
        return client.get("/api/alerts", params={**S, **filtres}, headers=superviseur).json()["total"]
    assert total(rule="R2") == 2
    assert total(icao24="e0000c") == 3
    assert total(icao24="e0000c", rule="R5") == 1
    assert total(start="2026-11-20T10:14:00Z", end="2026-11-20T10:15:00Z") == 2
    assert total(icao24="e00001") == 0
    assert client.get("/api/alerts", params={**S, "rule": "R9"}, headers=superviseur).status_code == 422
    assert client.get("/api/alerts", params={**S, "icao24": "xyz"}, headers=superviseur).status_code == 422


def test_pagination(client, superviseur):
    page = client.get("/api/alerts", params={**S, "limit": 4, "offset": 8}, headers=superviseur).json()
    assert page["total"] == 9 and len(page["alerts"]) == 1


def test_detail_d_une_alerte(client, superviseur):
    r3 = client.get("/api/alerts", params={**S, "icao24": "e00008"}, headers=superviseur).json()["alerts"][0]
    detail = client.get(f"/api/alerts/{r3['id']}", headers=superviseur).json()
    assert detail["rule_code"] == "R3" and detail["observed_value"] == 40 and detail["threshold"] == 25
    assert detail["unit"] == "m/s" and "-400 m en 10 s" in detail["message"]
    assert [o["baro_altitude_m"] for o in detail["source_observations"]] == [9000, 8600]
    assert client.get("/api/alerts/999999", headers=superviseur).status_code == 404
    assert client.get("/api/alerts/abc", headers=superviseur).status_code == 422


def test_tableau_de_bord(client, superviseur):
    corps = client.get("/api/dashboard", params=S, headers=superviseur).json()
    assert corps["tracked_aircraft"] == 12 and corps["alerts_total"] == 9
    assert corps["alerts_by_rule"] == {"R1": 1, "R2": 2, "R3": 2, "R4": 2, "R5": 2}
    assert corps["top_aircraft"][0] == {"icao24": "e0000c", "callsign": "MULTI", "alert_count": 3,
                                        "last_alert_at": "2026-11-20T10:16:10Z"}
    assert len(corps["recent_alerts"]) == 9


def test_regles_et_seuils(client, superviseur):
    regles = client.get("/api/rules", headers=superviseur).json()
    assert [r["code"] for r in regles] == ["R1", "R2", "R3", "R4", "R5"]
    assert {r["code"]: (r["threshold"], r["unit"]) for r in regles} == {
        "R1": (300, "s"), "R2": (60, "s"), "R3": (25, "m/s"), "R4": (5, "m/s²"), "R5": (90, "°")}


def test_modifier_un_seuil_puis_relancer_l_analyse(client, superviseur):
    avant = next(r for r in client.get("/api/rules", headers=superviseur).json() if r["code"] == "R4")
    try:
        modifiee = client.patch("/api/rules/R4", json={"threshold": 4.5}, headers=superviseur)
        assert modifiee.status_code == 200
        assert modifiee.json()["threshold"] == 4.5 and modifiee.json()["version"] == avant["version"] + 1
        # Seuil abaissé : le cas « exactement à 5 m/s² » du jeu étalon devient une alerte.
        bilan = client.post("/api/rules/evaluate", params=S, headers=superviseur).json()
        assert bilan["par_regle"]["R4"] == 1 and bilan["alertes_deja_presentes"] == 9
        r4 = client.get("/api/alerts", params={**S, "rule": "R4"}, headers=superviseur).json()["alerts"]
        assert {(a["threshold"], a["rule_version"]) for a in r4} == {(5, avant["version"]), (4.5, avant["version"] + 1)}
        # Relancer une seconde fois ne crée rien.
        assert client.post("/api/rules/evaluate", params=S, headers=superviseur).json()["alertes_creees"] == 0
    finally:
        client.patch("/api/rules/R4", json={"threshold": avant["threshold"]}, headers=superviseur)
        from aerosafe import storage
        with storage.connect() as conn:      # retire l'alerte de ce test pour ne pas gêner les autres
            conn.execute("DELETE FROM alerte WHERE rule_version > 1")


def test_seuil_invalide_refuse(client, superviseur):
    for corps in ({"threshold": 0}, {"threshold": -1}, {"threshold": "abc"}, {}, {"threshold": None}):
        assert client.patch("/api/rules/R1", json=corps, headers=superviseur).status_code == 422, corps
    assert client.patch("/api/rules/R5", json={"threshold": 200}, headers=superviseur).status_code == 422
    assert client.patch("/api/rules/R9", json={"threshold": 10}, headers=superviseur).status_code == 422
