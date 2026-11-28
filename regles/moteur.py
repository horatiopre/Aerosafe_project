"""Moteur de règles : lit les observations, applique R1 à R5, enregistre les alertes."""
from itertools import groupby
from aerosafe import storage
from . import calculs, depot


def evaluer(conn, source):
    """Évalue toutes les règles sur toutes les observations d'une source.

    L'opération peut être relancée autant de fois que voulu : la clé d'unicité des
    alertes garantit qu'un même événement n'est enregistré qu'une seule fois.
    Renvoie un bilan : aéronefs évalués, alertes créées, alertes déjà connues.
    """
    storage.check_source(source)
    regles = {regle["code"]: regle for regle in depot.lire_regles(conn)}
    etats = storage.all_states(conn, source)
    bilan = {"source": source, "horloge_reference": None, "aeronefs_evalues": 0,
             "alertes_creees": 0, "alertes_deja_presentes": 0,
             "par_regle": {code: 0 for code in depot.CODES}}
    if not etats:
        return bilan
    # Horloge de référence : l'instant du contact le plus récent de la source, et non
    # l'heure du poste. Un jeu de données rejoué donne ainsi toujours le même résultat.
    horloge = max(etat["last_contact"] for etat in etats)
    bilan["horloge_reference"] = horloge.isoformat().replace("+00:00", "Z")
    with conn.transaction():
        for icao24, groupe in groupby(etats, key=lambda etat: etat["icao24"]):
            groupe = list(groupe)
            bilan["aeronefs_evalues"] += 1
            indicatif = next((etat["callsign"] for etat in reversed(groupe) if etat["callsign"]), None)
            for declenchement in calculs.evaluer_aeronef(groupe, horloge, regles):
                if depot.enregistrer(conn, source, icao24, indicatif, regles[declenchement.regle], declenchement):
                    bilan["alertes_creees"] += 1
                    bilan["par_regle"][declenchement.regle] += 1
                else:
                    bilan["alertes_deja_presentes"] += 1
    return bilan
