"""Commandes du socle de données AeroSafe (Lot 1).

Exemples :
    python -m aerosafe init-db
    python -m aerosafe import data/jeu_etalon.jsonl
    python -m aerosafe collect --import-db
    python -m aerosafe watch --interval 30 --count 20 --evaluate
"""
import argparse
import json
import sys
import time
from pathlib import Path
from .observations import load_file, summary, timestamp
from . import storage, opensky

def parser():
    root = argparse.ArgumentParser(prog="aerosafe", description="AeroSafe : observations et trajectoires")
    sub = root.add_subparsers(dest="command", required=True)
    for name in ("validate", "import", "demo"):
        cmd = sub.add_parser(name)
        cmd.add_argument("file", help="Fichier JSONL au format observation v1")
    for name, text in (("collect", "Collecter un instantané OpenSky"),
                       ("watch", "Collecter en boucle, à intervalle régulier")):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("--bbox", type=float, nargs=4, default=opensky.DEFAULT_BBOX,
                         metavar=("LAT_MIN", "LON_MIN", "LAT_MAX", "LON_MAX"))
        cmd.add_argument("--directory", default="captures")
        cmd.add_argument("--use-cache-on-error", action="store_true")
        cmd.add_argument("--max-cache-age", type=float, default=3600)
        if name == "collect":
            cmd.add_argument("--import-db", action="store_true")
        else:
            cmd.add_argument("--interval", type=float, default=30,
                             help="Secondes entre deux collectes (minimum 10)")
            cmd.add_argument("--count", type=int, default=0,
                             help="Nombre de collectes ; 0 = jusqu'à Ctrl+C")
            cmd.add_argument("--evaluate", action="store_true",
                             help="Relancer le moteur de règles après chaque import")
    sub.add_parser("init-db")
    sub.add_parser("stats")
    cmd = sub.add_parser("trajectory")
    cmd.add_argument("icao24")
    cmd.add_argument("--source", choices=storage.SOURCES, default="synthetic")
    cmd.add_argument("--from", dest="start")
    cmd.add_argument("--to", dest="end")
    return root

def collect_once(args, import_db):
    """Une collecte : fichiers sauvegardés d'abord, import en base ensuite."""
    records, report = opensky.collect(args.directory, args.bbox,
                                     args.use_cache_on_error, args.max_cache_age)
    if import_db:
        try:
            with storage.connect() as conn:
                storage.migrate(conn)
                report["import"] = storage.import_records(
                    conn, records, mode="live" if report["mode"] == "live" else "replay")
        except Exception as exc:
            raise RuntimeError(
                "Collecte sauvegardée dans " + report["fichier_observations"]
                + "; import PostgreSQL non confirmé (" + type(exc).__name__ + ")."
            ) from None
        opensky.atomic_json(Path(report["fichier_rapport"]), report)
    return report

def evaluate_rules():
    """Appelle le moteur de règles (Lot 3) s'il est installé ; sinon l'indique sans échouer."""
    try:
        from regles import moteur
    except ImportError:
        return "moteur de règles absent"
    with storage.connect() as conn:
        bilan = moteur.evaluer(conn, "opensky")
    return f"{bilan['alertes_creees']} nouvelle(s) alerte(s)"

def watch(args):
    """Boucle de collecte. Une erreur (quota, réseau) est signalée puis la boucle continue."""
    if args.interval < 10:
        raise ValueError("Intervalle minimum : 10 secondes (résolution et quota OpenSky).")
    done = failed = 0
    try:
        while args.count <= 0 or done + failed < args.count:
            started = time.monotonic()
            try:
                report = collect_once(args, import_db=True)
                done += 1
                line = (f"[{report['collecte_source_utc']}] {report['mode']} : "
                        f"{report['import']['ajoutees']} ajoutée(s), "
                        f"{report['import']['deja_presentes']} déjà présente(s)")
                if args.evaluate:
                    line += " ; " + evaluate_rules()
            except (opensky.CollectionError, RuntimeError) as exc:
                failed += 1
                line = "Collecte échouée : " + str(exc)
            print(line, flush=True)
            if args.count > 0 and done + failed >= args.count:
                break
            time.sleep(max(0.0, args.interval - (time.monotonic() - started)))
    except KeyboardInterrupt:
        print("Arrêt demandé.", flush=True)
    return {"collectes_reussies": done, "collectes_echouees": failed}

def run(args):
    if args.command == "collect":
        return collect_once(args, args.import_db)
    if args.command == "watch":
        return watch(args)
    records = load_file(args.file) if args.command in ("validate", "import", "demo") else None
    if args.command == "validate":
        return summary(records)
    start = timestamp(args.start, "--from") if getattr(args, "start", None) else None
    end = timestamp(args.end, "--to") if getattr(args, "end", None) else None
    with storage.connect() as conn:
        if args.command == "init-db":
            return {"migrations_appliquees": storage.migrate(conn)}
        if args.command == "import":
            storage.migrate(conn)
            return storage.import_records(conn, records)
        if args.command == "stats":
            return storage.counts(conn)
        if args.command == "trajectory":
            return storage.trajectory(conn, args.icao24, args.source, start, end)
        if args.command == "demo":
            storage.migrate(conn)
            first = storage.import_records(conn, records)
            after_first = storage.counts(conn)
            second = storage.import_records(conn, records)
            after_second = storage.counts(conn)
            if second["ajoutees"] or after_first != after_second:
                raise RuntimeError("Échec du contrôle de déduplication.")
            return {
                "premier_import": first, "second_import": second,
                "totaux": after_second,
                "trajectoire": storage.trajectory(conn, records[0]["icao24"], records[0]["source"]),
            }

def main():
    args = parser().parse_args()
    try:
        result = run(args)
    except (ValueError, OSError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        # Ne jamais afficher une chaîne de connexion ou un secret dans un diagnostic.
        print(f"Opération interrompue ({type(exc).__name__}). Vérifier la base et les migrations.",
              file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
