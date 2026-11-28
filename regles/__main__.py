"""Commandes du moteur de règles AeroSafe (Lot 3).

Exemples :
    python -m regles evaluer --source synthetic
    python -m regles regles
    python -m regles alertes --source synthetic --regle R3
"""
import argparse
import json
import sys
from aerosafe import storage
from . import depot, moteur


def parser():
    root = argparse.ArgumentParser(prog="regles", description="AeroSafe : règles R1 à R5 et alertes")
    sub = root.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("evaluer", help="Appliquer les règles aux observations d'une source")
    cmd.add_argument("--source", choices=storage.SOURCES, default="opensky")
    sub.add_parser("regles", help="Afficher les règles et leurs seuils")
    cmd = sub.add_parser("alertes", help="Lister les alertes enregistrées")
    cmd.add_argument("--source", choices=storage.SOURCES, default="opensky")
    cmd.add_argument("--regle", choices=depot.CODES)
    cmd.add_argument("--icao24")
    cmd.add_argument("--limit", type=int, default=50)
    return root


def run(args):
    with storage.connect() as conn:
        storage.migrate(conn)
        if args.command == "evaluer":
            return moteur.evaluer(conn, args.source)
        if args.command == "regles":
            return depot.lire_regles(conn)
        total, alertes = depot.lister_alertes(conn, args.source, icao24=args.icao24,
                                              rule=args.regle, limit=args.limit)
        return {"total": total, "alertes": alertes}


def main():
    args = parser().parse_args()
    try:
        result = run(args)
    except (ValueError, OSError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
