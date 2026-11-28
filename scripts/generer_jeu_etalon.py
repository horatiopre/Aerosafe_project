"""Génère le jeu étalon AeroSafe : data/jeu_etalon.jsonl et data/alertes_attendues.json.

Le jeu étalon est un ensemble d'observations FICTIVES (source "synthetic") construit
pour que chaque règle R1 à R5 ait : un cas qui déclenche, un cas exactement au seuil
(sans alerte), un cas avec donnée manquante et des aéronefs normaux sans aucune alerte.

Les alertes attendues sont écrites à la main dans chaque scénario, indépendamment du
moteur : le test d'intégration compare ensuite le moteur à cette liste.

Le résultat est déterministe : relancer le script redonne exactement les mêmes fichiers.
    python scripts/generer_jeu_etalon.py
"""
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DEBUT = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)
PAS_S = 10
DUREE_S = 1800            # 30 minutes : de 10:00:00 à 10:30:00 UTC
ATTENDUES = []            # alertes que le moteur doit produire, ni plus ni moins


def iso(instant):
    return instant.isoformat().replace("+00:00", "Z")


def heure(texte):
    """ "10:15:10" -> instant UTC du jour du jeu étalon."""
    h, m, s = (int(partie) for partie in texte.split(":"))
    return DEBUT.replace(hour=h, minute=m, second=s)


def attendre(regle, icao24, instant, valeur):
    ATTENDUES.append({"rule_code": regle, "icao24": icao24,
                      "triggered_at": iso(instant), "observed_value": valeur})


def vol(icao24, indicatif, lat, lon, altitude, vitesse, route, fin_s=DUREE_S, modifier=None):
    """Simule un vol : un état toutes les 10 secondes, position calculée à l'estime.

    `modifier(t, etat)` permet à un scénario de changer altitude, vitesse ou route à
    l'instant t (en secondes depuis le début), de masquer une mesure pour cet état
    (etat["masquer"] = {"altitude"}) ou de renvoyer False pour sauter l'état.
    """
    etats = []
    etat = {"altitude": altitude, "vitesse": vitesse, "route": route, "position": True}
    for t in range(0, fin_s + 1, PAS_S):
        etat["masquer"] = set()   # une mesure masquée devient null dans le fichier
        garder = modifier(t, etat) if modifier else None
        if t > 0:
            distance = etat["vitesse"] * PAS_S
            lat += distance * math.cos(math.radians(etat["route"])) / 111320
            lon += distance * math.sin(math.radians(etat["route"])) / (111320 * math.cos(math.radians(lat)))
        if garder is False:
            continue
        instant = DEBUT + timedelta(seconds=t)
        avec_position = etat["position"]
        etats.append({
            "icao24": icao24, "source": "synthetic", "callsign": indicatif,
            "position_time": iso(instant) if avec_position else None,
            "last_contact": iso(instant + timedelta(seconds=1)),
            "latitude_deg": round(lat, 5) if avec_position else None,
            "longitude_deg": round(lon, 5) if avec_position else None,
            "baro_altitude_m": None if "altitude" in etat["masquer"] else etat["altitude"],
            "velocity_mps": None if "vitesse" in etat["masquer"] else etat["vitesse"],
            "true_track_deg": None if "route" in etat["masquer"] else etat["route"] % 360,
        })
    return etats


def scenarios():
    tous = []

    # 1. Vol de croisière normal : aucune alerte attendue.
    tous += vol("e00001", "NORM01", 48.20, 1.20, 10000, 230, 45)

    # 2. Montée normale, virage lent qui passe par le nord (… 358°, 0°, 2° …) et
    #    quelques altitudes manquantes : aucune alerte attendue.
    def montee(t, e):
        e["altitude"] = 3000 + t                                    # +10 m toutes les 10 s
        if t in (300, 310, 900): e["masquer"] = {"altitude"}
        e["route"] = (340 + t / 10 * 2) % 360                       # 2° par état
    tous += vol("e00002", "NORM02", 48.60, 2.00, 3000, 180, 340, modifier=montee)

    # 3. R1 : plus aucun contact après 10:18:01, soit 720 s avant la fin du jeu.
    tous += vol("e00003", "CTC01", 49.00, 2.50, 9000, 220, 90, fin_s=18 * 60)
    attendre("R1", "e00003", heure("10:18:01") + timedelta(seconds=300), 720.0)

    # 4. R1 exactement au seuil : dernier contact à 10:25:01, soit 300 s. Pas d'alerte.
    tous += vol("e00004", "CTC02", 48.40, 2.80, 9500, 210, 270, fin_s=25 * 60)

    # 5. R2 : la position se fige à 10:20:00 alors que le contact continue jusqu'à 10:30:01.
    def position_figee(t, e):
        e["position"] = t <= 20 * 60
    tous += vol("e00005", "POS01", 48.90, 1.60, 8000, 200, 180, modifier=position_figee)
    attendre("R2", "e00005", heure("10:20:00") + timedelta(seconds=60), 601.0)

    # 6. R2 exactement au seuil : dernière position à 10:29:01, dernier contact à 10:30:01.
    def position_limite(t, e):
        e["position"] = t <= 29 * 60
    etats = vol("e00006", "POS02", 49.30, 3.00, 8500, 205, 200, modifier=position_limite)
    for etat in etats:
        if etat["position_time"] == iso(heure("10:29:00")):
            etat["position_time"] = etat["last_contact"] = iso(heure("10:29:01"))
    tous += etats

    # 7. R2 sans aucune position valide : suivi de 10:00:01 à 10:30:01, soit 1800 s.
    def jamais_de_position(t, e):
        e["position"] = False
    tous += vol("e00007", "NOPOS", 48.00, 2.20, 7000, 190, 10, modifier=jamais_de_position)
    attendre("R2", "e00007", heure("10:00:01") + timedelta(seconds=60), 1800.0)

    # 8. R3 : -400 m en 10 s à 10:10:10 (40 m/s). Puis -250 m en 10 s à 10:20:10
    #    (25 m/s, exactement au seuil : pas d'alerte). Puis une altitude manquante à
    #    10:25:00 entourée de +300 m en 20 s (15 m/s : pas d'alerte). Enfin un trou de
    #    120 s avec -1650 m : intervalle trop long, pas de comparaison.
    def altitude(t, e):
        if t == 610: e["altitude"] = 8600
        if t == 1210: e["altitude"] = 8350
        if t == 1500: e["masquer"] = {"altitude"}
        if t == 1510: e["altitude"] = 8650
        if 1630 <= t <= 1730: return False
        if t == 1740: e["altitude"] = 7000
    tous += vol("e00008", "ALT01", 49.50, 1.90, 9000, 215, 135, modifier=altitude)
    attendre("R3", "e00008", heure("10:10:10"), 40.0)

    # 9. R4 : +80 m/s en 10 s à 10:12:10 (8 m/s²). Puis -50 m/s en 10 s à 10:22:10
    #    (5 m/s², exactement au seuil : pas d'alerte).
    def vitesse(t, e):
        if t == 730: e["vitesse"] = 300
        if t == 1330: e["vitesse"] = 250
    tous += vol("e00009", "VIT01", 48.30, 3.40, 9800, 220, 300, modifier=vitesse)
    attendre("R4", "e00009", heure("10:12:10"), 8.0)

    # 10. R5 : 359° -> 1° à 10:05:10 (écart 2°, pas d'alerte), 1° -> 359° à 10:06:10
    #     (sens inverse, 2°), 359° -> 120° à 10:15:10 (écart 121° : alerte), route
    #     manquante à 10:18:00, puis 120° -> 210° à 10:22:10 (90°, exactement au seuil).
    def route(t, e):
        if t == 310: e["route"] = 1
        if t == 370: e["route"] = 359
        if t == 910: e["route"] = 120
        if t == 1080: e["masquer"] = {"route"}
        if t == 1330: e["route"] = 210
    tous += vol("e0000a", "CAP01", 48.70, 2.60, 6000, 200, 359, modifier=route)
    attendre("R5", "e0000a", heure("10:15:10"), 121.0)

    # 11. Roulage au sol à 8 m/s avec une route très instable : R5 ne s'applique pas
    #     en dessous de 30 m/s, aucune alerte.
    def roulage(t, e):
        e["route"] = (t / 10 * 150) % 360
    tous += vol("e0000b", "SOL01", 49.01, 2.55, 100, 8, 0, modifier=roulage)

    # 12. Trois règles sur le même aéronef : -500 m et +90 m/s à 10:14:10 (R3 et R4),
    #     puis demi-tour 90° -> 270° à 10:16:10 (R5, écart 180°).
    def cumul(t, e):
        if t == 850: e["altitude"], e["vitesse"] = 7500, 290
        if t == 970: e["route"] = 270
    tous += vol("e0000c", "MULTI", 48.80, 1.30, 8000, 200, 90, modifier=cumul)
    attendre("R3", "e0000c", heure("10:14:10"), 50.0)
    attendre("R4", "e0000c", heure("10:14:10"), 9.0)
    attendre("R5", "e0000c", heure("10:16:10"), 180.0)
    return tous


def main():
    etats = scenarios()
    hasard = random.Random(2026)
    lignes = etats + hasard.sample(etats, 25)     # 25 doublons exacts
    hasard.shuffle(lignes)                        # données reçues dans le désordre
    with (RACINE / "data" / "jeu_etalon.jsonl").open("w", encoding="utf-8", newline="\n") as flux:
        for ligne in lignes:
            flux.write(json.dumps(ligne, ensure_ascii=False, separators=(",", ":")) + "\n")
    attendues = sorted(ATTENDUES, key=lambda a: (a["triggered_at"], a["icao24"], a["rule_code"]))
    resume = {
        "description": "Alertes que le moteur doit produire sur data/jeu_etalon.jsonl avec les seuils par défaut.",
        "horloge_reference": iso(DEBUT + timedelta(seconds=DUREE_S + 1)),
        "lignes": len(lignes), "observations_distinctes": len(etats),
        "aeronefs": len({etat["icao24"] for etat in etats}),
        "alertes": attendues,
    }
    (RACINE / "data" / "alertes_attendues.json").write_text(
        json.dumps(resume, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({cle: resume[cle] for cle in ("lignes", "observations_distinctes", "aeronefs")}
                     | {"alertes_attendues": len(attendues)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
