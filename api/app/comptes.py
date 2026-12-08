"""Comptes utilisateurs (table `compte`, migration 003).

En ligne de commande :
    python -m app.comptes demo                      crée les deux comptes de démonstration
    python -m app.comptes creer alice superviseur   crée un compte (mot de passe demandé)
"""
import getpass
import re
import sys

from aerosafe import storage
from app.security import EMPREINTE_FACTICE, ROLES, hash_password, verify_password

IDENTIFIANT = re.compile(r"^[a-z0-9_.-]{3,32}$")
# Comptes de démonstration : mots de passe publics, à ne jamais utiliser hors démo locale.
COMPTES_DEMO = (("utilisateur", "utilisateur123", "utilisateur"),
                ("superviseur", "superviseur123", "superviseur"))


def creer(conn, username, password, role):
    username = (username or "").strip().lower()
    if not IDENTIFIANT.fullmatch(username):
        raise ValueError("Identifiant : 3 à 32 caractères parmi a-z, 0-9, point, tiret, souligné.")
    if role not in ROLES:
        raise ValueError("Rôle inconnu : utilisateur ou superviseur.")
    if len(password or "") < 8:
        raise ValueError("Le mot de passe doit contenir au moins 8 caractères.")
    row = conn.execute("""
        INSERT INTO compte (username, password_hash, role) VALUES (%s, %s, %s)
        ON CONFLICT (username) DO NOTHING RETURNING id
    """, (username, hash_password(password), role)).fetchone()
    return row is not None


def authentifier(conn, username, password):
    """Renvoie {"username", "role"} si l'identifiant et le mot de passe sont bons, sinon None."""
    row = conn.execute("SELECT username, password_hash, role FROM compte WHERE username = %s",
                       ((username or "").strip().lower(),)).fetchone()
    if row is None:
        verify_password(password or "", EMPREINTE_FACTICE)
        return None
    if not verify_password(password or "", row[1]):
        return None
    return {"username": row[0], "role": row[2]}


def creer_comptes_demo(conn):
    """Crée les comptes de démonstration si la table est vide. Renvoie le nombre créé."""
    if conn.execute("SELECT count(*) FROM compte").fetchone()[0]:
        return 0
    return sum(creer(conn, *compte) for compte in COMPTES_DEMO)


def main(arguments):
    with storage.connect() as conn:
        storage.migrate(conn)
        if arguments == ["demo"]:
            print(f"{creer_comptes_demo(conn)} compte(s) de démonstration créé(s).")
            return 0
        if len(arguments) == 3 and arguments[0] == "creer":
            try:
                cree = creer(conn, arguments[1], getpass.getpass("Mot de passe : "), arguments[2])
            except ValueError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            print("Compte créé." if cree else "Cet identifiant existe déjà.")
            return 0 if cree else 1
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
