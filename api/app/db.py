"""Connexion PostgreSQL pour les routes : une connexion par requête, toujours refermée."""
from aerosafe import storage


def connexion():
    conn = storage.connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
