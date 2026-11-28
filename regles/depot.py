"""Lecture et écriture des règles et des alertes en base (tables du Lot 3).

L'API (Lot 2) appelle ces fonctions pour le tableau de bord et la supervision :
elle n'écrit pas elle-même de SQL sur les tables `regle` et `alerte`.
"""
import json
from aerosafe.observations import aircraft_id
from aerosafe.storage import as_dicts, check_period, check_source

CODES = ("R1", "R2", "R3", "R4", "R5")
COLONNES_ALERTE = """id, icao24, callsign, source, rule_code, rule_version, triggered_at,
                     observed_value, threshold, unit, message"""


def check_code(code):
    if code not in CODES:
        raise ValueError("Règle inconnue : R1 à R5.")
    return code


# --- Règles -------------------------------------------------------------------

def lire_regles(conn):
    cursor = conn.execute("""
        SELECT code, name, description, threshold, unit, parameters, version, updated_at
        FROM regle ORDER BY code
    """)
    return as_dicts(cursor, cursor.fetchall())


def modifier_seuil(conn, code, seuil):
    """Change le seuil d'une règle : nouvelle version, ancienne conservée dans l'historique.

    Renvoie la règle mise à jour. Les alertes déjà enregistrées ne sont pas modifiées :
    elles gardent le seuil et la version qui les ont déclenchées.
    """
    check_code(code)
    if isinstance(seuil, bool) or not isinstance(seuil, (int, float)) or not 0 < seuil < 1e9:
        raise ValueError("Le seuil doit être un nombre strictement positif.")
    if code == "R5" and seuil >= 180:
        raise ValueError("Pour R5, le seuil doit rester inférieur à 180° (écart circulaire maximal).")
    with conn.transaction():
        row = conn.execute("""
            UPDATE regle SET threshold = %s, version = version + 1, updated_at = CURRENT_TIMESTAMP
            WHERE code = %s RETURNING version, threshold, parameters
        """, (float(seuil), code)).fetchone()
        conn.execute("""
            INSERT INTO regle_version (code, version, threshold, parameters) VALUES (%s, %s, %s, %s)
        """, (code, row[0], row[1], json.dumps(row[2])))
    return next(regle for regle in lire_regles(conn) if regle["code"] == code)


# --- Alertes ------------------------------------------------------------------

def enregistrer(conn, source, icao24, callsign, regle, declenchement):
    """Enregistre une alerte et ses observations. Renvoie False si elle existait déjà."""
    cle = ":".join([declenchement.regle, source, icao24,
                    "-".join(str(identifiant) for identifiant in declenchement.observations)])
    row = conn.execute("""
        INSERT INTO alerte (dedup_key, icao24, callsign, source, rule_code, rule_version,
                            triggered_at, observed_value, threshold, unit, message)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (dedup_key) DO NOTHING RETURNING id
    """, (cle, icao24, callsign, source, regle["code"], regle["version"], declenchement.instant,
          declenchement.valeur, regle["threshold"], regle["unit"], declenchement.message)).fetchone()
    if row is None:
        return False
    for identifiant in declenchement.observations:
        conn.execute("INSERT INTO alerte_observation (alerte_id, observation_id) VALUES (%s, %s)",
                     (row[0], identifiant))
    return True


def filtres_alertes(source, start, end, icao24=None, rule=None):
    check_period(start, end)
    filtres, valeurs = ["source = %s"], [check_source(source)]
    if start is not None:
        filtres.append("triggered_at >= %s"); valeurs.append(start)
    if end is not None:
        filtres.append("triggered_at < %s"); valeurs.append(end)
    if icao24:
        filtres.append("icao24 = %s"); valeurs.append(aircraft_id(icao24))
    if rule:
        filtres.append("rule_code = %s"); valeurs.append(check_code(rule))
    return " AND ".join(filtres), valeurs


def lister_alertes(conn, source, start=None, end=None, icao24=None, rule=None, limit=50, offset=0):
    """Alertes filtrées, la plus récente d'abord. Renvoie (total, page)."""
    where, valeurs = filtres_alertes(source, start, end, icao24, rule)
    total = conn.execute("SELECT count(*) FROM alerte WHERE " + where, valeurs).fetchone()[0]
    cursor = conn.execute(
        "SELECT " + COLONNES_ALERTE + " FROM alerte WHERE " + where
        + " ORDER BY triggered_at DESC, id DESC LIMIT %s OFFSET %s",
        valeurs + [max(1, min(int(limit), 500)), max(0, int(offset))])
    return total, as_dicts(cursor, cursor.fetchall())


def detail_alerte(conn, identifiant):
    """Une alerte avec sa règle et les observations qui l'ont déclenchée, ou None."""
    cursor = conn.execute("""
        SELECT a.id, a.icao24, a.callsign, a.source, a.rule_code, a.rule_version, a.triggered_at,
               a.observed_value, a.threshold, a.unit, a.message, a.created_at,
               r.name AS rule_name, r.description AS rule_description,
               r.threshold AS current_threshold, r.version AS current_version,
               v.parameters AS rule_parameters
        FROM alerte a
        JOIN regle r ON r.code = a.rule_code
        JOIN regle_version v ON v.code = a.rule_code AND v.version = a.rule_version
        WHERE a.id = %s
    """, (identifiant,))
    rows = as_dicts(cursor, cursor.fetchall())
    if not rows:
        return None
    alerte = rows[0]
    cursor = conn.execute("""
        SELECT o.id, o.position_time, o.last_contact, o.latitude_deg, o.longitude_deg,
               o.baro_altitude_m, o.velocity_mps, o.true_track_deg
        FROM alerte_observation ao JOIN observation o ON o.id = ao.observation_id
        WHERE ao.alerte_id = %s ORDER BY o.last_contact, o.id
    """, (identifiant,))
    alerte["source_observations"] = as_dicts(cursor, cursor.fetchall())
    return alerte


def tableau_de_bord(conn, source, start=None, end=None, recentes=10):
    """Synthèse pour le Superviseur : volumes, alertes par règle, aéronefs les plus concernés."""
    where, valeurs = filtres_alertes(source, start, end)
    par_regle = {code: 0 for code in CODES}
    par_regle.update(dict(conn.execute(
        "SELECT rule_code, count(*) FROM alerte WHERE " + where + " GROUP BY rule_code", valeurs).fetchall()))
    cursor = conn.execute(
        "SELECT icao24, max(callsign) AS callsign, count(*) AS alert_count, max(triggered_at) AS last_alert_at"
        " FROM alerte WHERE " + where
        + " GROUP BY icao24 ORDER BY alert_count DESC, last_alert_at DESC, icao24 LIMIT 10", valeurs)
    aeronefs = as_dicts(cursor, cursor.fetchall())
    _, dernieres = lister_alertes(conn, source, start, end, limit=recentes)
    return {
        "alerts_total": sum(par_regle.values()),
        "alerts_by_rule": par_regle,
        "aircraft_with_alerts": conn.execute(
            "SELECT count(DISTINCT icao24) FROM alerte WHERE " + where, valeurs).fetchone()[0],
        "top_aircraft": aeronefs,
        "recent_alerts": dernieres,
    }
