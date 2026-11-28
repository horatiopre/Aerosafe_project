"""Calcul des règles R1 à R5, sans base de données.

Chaque fonction reçoit les états d'UN aéronef (liste de dictionnaires) et renvoie
la liste des déclenchements. Rien n'est lu ni écrit ici : ces fonctions sont donc
faciles à tester avec quelques lignes de données.

Principes communs à toutes les règles :
- une donnée absente (None) n'est jamais remplacée par zéro : la comparaison est ignorée ;
- le seuil est strict : une valeur exactement égale au seuil ne déclenche pas d'alerte ;
- un déclenchement cite les observations utilisées, pour pouvoir expliquer l'alerte.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Declenchement:
    regle: str                  # "R1" à "R5"
    instant: datetime           # moment où le seuil est dépassé (heure des données)
    valeur: float               # valeur observée, dans l'unité de la règle
    observations: tuple         # identifiants des observations à l'origine du calcul
    message: str                # explication lisible par le Superviseur


def ecart_circulaire(a, b):
    """Plus petit angle entre deux directions, de 0 à 180 degrés.

    Sur un cercle, passer de 359° à 1° est un écart de 2° et non de 358°.
    """
    ecart = abs(a - b) % 360
    return 360 - ecart if ecart > 180 else ecart


def nombre(valeur):
    """Affiche 300.0 comme « 300 » et 2.5 comme « 2.5 »."""
    return f"{valeur:g}"


def positions_valides(etats):
    """États qui portent une position exploitable, un seul par heure de position, triés.

    Deux états peuvent partager la même heure de position (seul le contact a changé) :
    on garde le plus récent, comme le fait la trajectoire du Lot 1.
    """
    par_instant = {}
    for etat in etats:
        if etat["position_time"] is None or etat["latitude_deg"] is None or etat["longitude_deg"] is None:
            continue
        actuel = par_instant.get(etat["position_time"])
        if actuel is None or (etat["last_contact"], etat["id"]) > (actuel["last_contact"], actuel["id"]):
            par_instant[etat["position_time"]] = etat
    return [par_instant[instant] for instant in sorted(par_instant)]


def paires_comparables(points, champ, intervalle_max_s):
    """Couples d'observations consécutives où `champ` est connu des deux côtés.

    Une observation sans la mesure est sautée : on compare alors ses deux voisines,
    à condition que l'intervalle de temps reste cohérent (0 < durée <= intervalle_max_s).
    """
    connus = [point for point in points if point[champ] is not None]
    for avant, apres in zip(connus, connus[1:]):
        duree = (apres["position_time"] - avant["position_time"]).total_seconds()
        if 0 < duree <= intervalle_max_s:
            yield avant, apres, duree


def evaluer_r1(etats, horloge, seuil_s, fenetre_max_s=3600):
    """R1 — contact perdu : plus aucun message de l'aéronef depuis plus de `seuil_s`.

    `horloge` est l'heure de référence : celle de la dernière collecte de la source.
    Au-delà de `fenetre_max_s`, l'aéronef est considéré comme sorti du suivi.
    """
    if not etats:
        return []
    dernier = max(etats, key=lambda etat: (etat["last_contact"], etat["id"]))
    retard = (horloge - dernier["last_contact"]).total_seconds()
    if not seuil_s < retard <= fenetre_max_s:
        return []
    return [Declenchement(
        "R1", dernier["last_contact"] + timedelta(seconds=seuil_s), retard, (dernier["id"],),
        f"Aucun contact depuis {nombre(retard)} s (seuil {nombre(seuil_s)} s).")]


def evaluer_r2(etats, seuil_s):
    """R2 — position ancienne : l'aéronef émet encore, mais sa position ne se met plus à jour.

    On compare le dernier contact à la dernière position valide du même aéronef.
    R2 reste distincte de R1 : un aéronef qui disparaît perd contact ET position en
    même temps, l'écart entre les deux reste donc faible et R2 ne se déclenche pas.
    """
    if not etats:
        return []
    dernier_contact = max(etat["last_contact"] for etat in etats)
    positions = positions_valides(etats)
    if positions:
        reference = positions[-1]
        depart = reference["position_time"]
        detail = "Dernière position valide vieille de"
    else:
        # Cas sans aucune position valide : on mesure depuis le premier contact reçu.
        reference = min(etats, key=lambda etat: (etat["last_contact"], etat["id"]))
        depart = reference["last_contact"]
        detail = "Aucune position valide depuis le début du suivi, soit"
    ecart = (dernier_contact - depart).total_seconds()
    if ecart <= seuil_s:
        return []
    return [Declenchement(
        "R2", depart + timedelta(seconds=seuil_s), ecart, (reference["id"],),
        f"{detail} {nombre(ecart)} s alors que le contact continue (seuil {nombre(seuil_s)} s).")]


def evaluer_r3(etats, seuil_mps, intervalle_max_s=60):
    """R3 — variation d'altitude : taux vertical (m/s) supérieur au seuil entre deux mesures."""
    resultats = []
    for avant, apres, duree in paires_comparables(positions_valides(etats), "baro_altitude_m", intervalle_max_s):
        variation = apres["baro_altitude_m"] - avant["baro_altitude_m"]
        taux = abs(variation) / duree
        if taux > seuil_mps:
            resultats.append(Declenchement(
                "R3", apres["position_time"], round(taux, 2), (avant["id"], apres["id"]),
                f"Altitude : {variation:+.0f} m en {nombre(duree)} s, soit {taux:.1f} m/s "
                f"(seuil {nombre(seuil_mps)} m/s)."))
    return resultats


def evaluer_r4(etats, seuil_mps2, intervalle_max_s=60):
    """R4 — variation de vitesse : accélération (m/s²) supérieure au seuil entre deux mesures."""
    resultats = []
    for avant, apres, duree in paires_comparables(positions_valides(etats), "velocity_mps", intervalle_max_s):
        variation = apres["velocity_mps"] - avant["velocity_mps"]
        acceleration = abs(variation) / duree
        if acceleration > seuil_mps2:
            resultats.append(Declenchement(
                "R4", apres["position_time"], round(acceleration, 2), (avant["id"], apres["id"]),
                f"Vitesse : {variation:+.0f} m/s en {nombre(duree)} s, soit {acceleration:.1f} m/s² "
                f"(seuil {nombre(seuil_mps2)} m/s²)."))
    return resultats


def evaluer_r5(etats, seuil_deg, intervalle_max_s=30, vitesse_min_mps=30):
    """R5 — changement de direction : écart circulaire de route supérieur au seuil.

    À très basse vitesse (roulage au sol), la route mesurée n'a pas de sens : la
    comparaison n'est faite que si les deux vitesses sont connues et >= vitesse_min_mps.
    """
    resultats = []
    for avant, apres, duree in paires_comparables(positions_valides(etats), "true_track_deg", intervalle_max_s):
        vitesses = (avant["velocity_mps"], apres["velocity_mps"])
        if any(vitesse is None or vitesse < vitesse_min_mps for vitesse in vitesses):
            continue
        ecart = ecart_circulaire(avant["true_track_deg"], apres["true_track_deg"])
        if ecart > seuil_deg:
            resultats.append(Declenchement(
                "R5", apres["position_time"], round(ecart, 2), (avant["id"], apres["id"]),
                f"Route : de {nombre(avant['true_track_deg'])}° à {nombre(apres['true_track_deg'])}° "
                f"en {nombre(duree)} s, soit un écart de {ecart:.1f}° (seuil {nombre(seuil_deg)}°)."))
    return resultats


def evaluer_aeronef(etats, horloge, regles):
    """Applique les cinq règles aux états d'un aéronef.

    `regles` associe chaque code à son seuil et à ses paramètres, tels que lus en base.
    """
    def reglage(code):
        regle = regles[code]
        return regle["threshold"], regle.get("parameters") or {}

    resultats = []
    seuil, parametres = reglage("R1")
    resultats += evaluer_r1(etats, horloge, seuil, parametres.get("fenetre_max_s", 3600))
    seuil, parametres = reglage("R2")
    resultats += evaluer_r2(etats, seuil)
    seuil, parametres = reglage("R3")
    resultats += evaluer_r3(etats, seuil, parametres.get("intervalle_max_s", 60))
    seuil, parametres = reglage("R4")
    resultats += evaluer_r4(etats, seuil, parametres.get("intervalle_max_s", 60))
    seuil, parametres = reglage("R5")
    resultats += evaluer_r5(etats, seuil, parametres.get("intervalle_max_s", 30),
                            parametres.get("vitesse_min_mps", 30))
    return resultats
