"""Requêtes PostgreSQL ; le pilote est chargé seulement à la connexion.

Ce module est la seule porte d'entrée vers les tables `aeronef` et `observation`.
L'API (Lot 2) et le moteur de règles (Lot 3) passent par ces fonctions : ils
n'écrivent pas eux-mêmes de SQL sur les observations.
"""
import hashlib
import os
import re
from pathlib import Path
from .observations import aircraft_id, fingerprint, serializable

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
SOURCES = ("synthetic", "opensky")
MAX_ROWS = 10000

def connect():
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError(
            "Pilote PostgreSQL absent. Utiliser Docker ou installer requirements.txt."
        ) from exc
    options = "-c timezone=UTC"
    # AEROSAFE_SCHEMA isole les tests dans un schéma temporaire, sans toucher aux vraies tables.
    schema = os.environ.get("AEROSAFE_SCHEMA", "")
    if schema:
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema):
            raise RuntimeError("AEROSAFE_SCHEMA invalide : lettres minuscules, chiffres et _ uniquement.")
        options += " -c search_path=" + schema
    try:
        return psycopg.connect(connect_timeout=5, options=options)
    except psycopg.OperationalError as exc:
        raise RuntimeError(
            "Connexion PostgreSQL impossible. Vérifier le service et les variables PG*."
        ) from exc

def migrate(conn):
    applied = []
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(7418351)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migration (
                name text PRIMARY KEY,
                sha256 char(64) NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        known = dict(conn.execute("SELECT name, sha256 FROM schema_migration").fetchall())
        for path in sorted(MIGRATIONS.glob("*.sql")):
            sql = path.read_text(encoding="utf-8")
            digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            if path.name in known:
                if known[path.name] != digest:
                    raise ValueError(f"Migration déjà appliquée et modifiée : {path.name}")
                continue
            conn.execute(sql)
            conn.execute("INSERT INTO schema_migration (name, sha256) VALUES (%s, %s)",
                         (path.name, digest))
            applied.append(path.name)
    return applied

def import_records(conn, records, mode="replay"):
    if mode not in ("live", "replay"):
        raise ValueError("Mode invalide.")
    inserted = 0
    with conn.transaction():
        for record in records:
            conn.execute("INSERT INTO aeronef (icao24) VALUES (%s) ON CONFLICT DO NOTHING",
                         (record["icao24"],))
            params = dict(record, fingerprint=fingerprint(record), ingest_mode=mode)
            row = conn.execute("""
                INSERT INTO observation
                    (fingerprint, icao24, source, callsign, position_time, last_contact,
                     ingest_mode, latitude_deg, longitude_deg, baro_altitude_m,
                     velocity_mps, true_track_deg)
                VALUES
                    (%(fingerprint)s, %(icao24)s, %(source)s, %(callsign)s,
                     %(position_time)s, %(last_contact)s, %(ingest_mode)s,
                     %(latitude_deg)s, %(longitude_deg)s, %(baro_altitude_m)s,
                     %(velocity_mps)s, %(true_track_deg)s)
                ON CONFLICT (fingerprint) DO NOTHING
                RETURNING id
            """, params).fetchone()
            inserted += row is not None
    return {"lues": len(records), "ajoutees": inserted,
            "deja_presentes": len(records) - inserted}

def check_source(source):
    if source not in SOURCES:
        raise ValueError("Source invalide : synthetic ou opensky.")
    return source

def check_period(start, end):
    if start is not None and end is not None and start >= end:
        raise ValueError("Le début doit précéder la fin de la période.")

def as_dicts(cursor, rows):
    """Transforme des lignes SQL en dictionnaires JSON (dates en ISO 8601 UTC)."""
    columns = [column.name for column in cursor.description]
    return [serializable(dict(zip(columns, row))) for row in rows]

def counts(conn):
    return {
        "aeronefs": conn.execute("SELECT count(*) FROM aeronef").fetchone()[0],
        "observations": conn.execute("SELECT count(*) FROM observation").fetchone()[0],
    }

def trajectory(conn, icao24, source="synthetic", start=None, end=None):
    icao24 = aircraft_id(icao24)
    check_source(source)
    check_period(start, end)
    filters = [
        "icao24 = %s", "source = %s", "position_time IS NOT NULL",
        "latitude_deg IS NOT NULL", "longitude_deg IS NOT NULL",
    ]
    values = [icao24, source]
    if start is not None:
        filters.append("position_time >= %s"); values.append(start)
    if end is not None:
        filters.append("position_time < %s"); values.append(end)
    # Les fragments SQL ci-dessus sont constants ; toutes les entrées restent paramétrées.
    cursor = conn.execute("""
        SELECT DISTINCT ON (position_time)
            icao24, source, callsign, position_time, last_contact,
            latitude_deg, longitude_deg, baro_altitude_m, velocity_mps, true_track_deg
        FROM observation WHERE """ + " AND ".join(filters) + """
        ORDER BY position_time ASC, last_contact DESC, id DESC
        LIMIT 10001
    """, values)
    rows = cursor.fetchall()
    if len(rows) > MAX_ROWS:
        raise ValueError("Plus de 10000 points : sélectionner une période plus courte.")
    return as_dicts(cursor, rows)

# --- Lectures utilisées par l'API (Lot 2) -------------------------------------

def freshness(conn, source):
    """État des données d'une source : volumes, dernière collecte, dernier contact."""
    check_source(source)
    cursor = conn.execute("""
        SELECT count(*) AS observation_count,
               count(DISTINCT icao24) AS aircraft_count,
               min(last_contact) AS first_contact,
               max(last_contact) AS last_contact,
               max(collected_at) AS last_collected_at,
               (array_agg(ingest_mode ORDER BY collected_at DESC, id DESC))[1] AS last_ingest_mode
        FROM observation WHERE source = %s
    """, (source,))
    return as_dicts(cursor, cursor.fetchall())[0]

AIRCRAFT_SUMMARY = """
    SELECT icao24,
           (array_agg(callsign ORDER BY last_contact DESC)
                FILTER (WHERE callsign IS NOT NULL))[1] AS callsign,
           min(last_contact) AS first_seen,
           max(last_contact) AS last_seen,
           count(*) AS observation_count,
           count(*) FILTER (WHERE latitude_deg IS NOT NULL
                              AND longitude_deg IS NOT NULL) AS position_count
    FROM observation
"""

def search_aircraft(conn, query, source, limit=20):
    """Recherche par début d'identifiant ICAO24 ou d'indicatif, sans tenir compte de la casse."""
    check_source(source)
    text = (query or "").strip()
    if not text or len(text) > 16:
        raise ValueError("La recherche doit contenir entre 1 et 16 caractères.")
    # % et _ sont des jokers de LIKE : on les neutralise pour chercher le texte exact.
    pattern = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    cursor = conn.execute(AIRCRAFT_SUMMARY + """
        WHERE source = %s AND icao24 IN (
            SELECT icao24 FROM observation
            WHERE source = %s AND (icao24 LIKE lower(%s) OR upper(callsign) LIKE upper(%s)))
        GROUP BY icao24 ORDER BY last_seen DESC, icao24 LIMIT %s
    """, (source, source, pattern, pattern, max(1, min(int(limit), 100))))
    return as_dicts(cursor, cursor.fetchall())

def aircraft(conn, icao24, source):
    """Fiche d'un aéronef, ou None s'il n'a aucune observation dans cette source."""
    icao24 = aircraft_id(icao24)
    check_source(source)
    cursor = conn.execute(AIRCRAFT_SUMMARY + "WHERE source = %s AND icao24 = %s GROUP BY icao24",
                          (source, icao24))
    rows = as_dicts(cursor, cursor.fetchall())
    return rows[0] if rows else None

def latest_positions(conn, source, limit=2000):
    """Dernière position valide de chaque aéronef : la vue d'ensemble de la carte."""
    check_source(source)
    cursor = conn.execute("""
        SELECT DISTINCT ON (icao24)
            icao24, callsign, position_time, last_contact,
            latitude_deg, longitude_deg, baro_altitude_m, velocity_mps, true_track_deg
        FROM observation
        WHERE source = %s AND position_time IS NOT NULL
          AND latitude_deg IS NOT NULL AND longitude_deg IS NOT NULL
        ORDER BY icao24, position_time DESC, last_contact DESC, id DESC
        LIMIT %s
    """, (source, max(1, min(int(limit), 5000))))
    return as_dicts(cursor, cursor.fetchall())

def period_filters(icao24, source, start, end):
    """Filtre commun : la période porte sur last_contact, toujours renseigné."""
    check_period(start, end)
    filters, values = ["icao24 = %s", "source = %s"], [aircraft_id(icao24), check_source(source)]
    if start is not None:
        filters.append("last_contact >= %s"); values.append(start)
    if end is not None:
        filters.append("last_contact < %s"); values.append(end)
    return " AND ".join(filters), values

def observations(conn, icao24, source, start=None, end=None):
    """Tous les états d'un aéronef sur la période, y compris ceux sans position."""
    where, values = period_filters(icao24, source, start, end)
    cursor = conn.execute("""
        SELECT id, icao24, source, callsign, position_time, last_contact, collected_at,
               ingest_mode, latitude_deg, longitude_deg, baro_altitude_m,
               velocity_mps, true_track_deg
        FROM observation WHERE """ + where + """
        ORDER BY last_contact ASC, id ASC LIMIT %s
    """, values + [MAX_ROWS + 1])
    rows = cursor.fetchall()
    if len(rows) > MAX_ROWS:
        raise ValueError("Plus de 10000 observations : sélectionner une période plus courte.")
    return as_dicts(cursor, rows)

def statistics(conn, icao24, source, start=None, end=None):
    """Statistiques simples de la période ; les valeurs absentes sont comptées, pas remplacées."""
    where, values = period_filters(icao24, source, start, end)
    cursor = conn.execute("""
        SELECT count(*) AS observation_count,
               min(baro_altitude_m) AS altitude_min, max(baro_altitude_m) AS altitude_max,
               avg(baro_altitude_m) AS altitude_mean,
               count(*) FILTER (WHERE baro_altitude_m IS NULL) AS altitude_missing,
               min(velocity_mps) AS velocity_min, max(velocity_mps) AS velocity_max,
               avg(velocity_mps) AS velocity_mean,
               count(*) FILTER (WHERE velocity_mps IS NULL) AS velocity_missing
        FROM observation WHERE """ + where, values)
    return as_dicts(cursor, cursor.fetchall())[0]

def all_states(conn, source):
    """Tous les états d'une source, groupables par aéronef : l'entrée du moteur de règles (Lot 3)."""
    check_source(source)
    cursor = conn.execute("""
        SELECT id, icao24, callsign, position_time, last_contact,
               latitude_deg, longitude_deg, baro_altitude_m, velocity_mps, true_track_deg
        FROM observation WHERE source = %s
        ORDER BY icao24, last_contact, id
    """, (source,))
    columns = [column.name for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]
