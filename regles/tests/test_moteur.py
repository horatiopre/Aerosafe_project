"""Tests d'intégration du moteur sur PostgreSQL, dans un schéma temporaire isolé.

Le test principal rejoue le jeu étalon et compare les alertes produites à
data/alertes_attendues.json, écrit indépendamment du moteur.
"""
import json
import os
import unittest
import uuid
from pathlib import Path
from aerosafe import storage
from aerosafe.observations import load_file
from regles import depot, moteur

RACINE = Path(__file__).resolve().parents[2]
ETALON = RACINE / "data" / "jeu_etalon.jsonl"
ATTENDUES = json.loads((RACINE / "data" / "alertes_attendues.json").read_text(encoding="utf-8"))


@unittest.skipUnless(os.environ.get("AEROSAFE_INTEGRATION") == "1",
                     "PostgreSQL requis : définir AEROSAFE_INTEGRATION=1")
class MoteurSurJeuEtalon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from psycopg import sql
        cls.conn = storage.connect()
        cls.conn.autocommit = True
        cls.schema = "aerosafe_test_" + uuid.uuid4().hex
        cls.conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cls.schema)))
        cls.addClassCleanup(cls.nettoyer)
        cls.conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cls.schema)))
        storage.migrate(cls.conn)
        cls.observations = load_file(ETALON)

    @classmethod
    def nettoyer(cls):
        from psycopg import sql
        try:
            cls.conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(cls.schema)))
        finally:
            cls.conn.close()

    def setUp(self):
        self.conn.execute("TRUNCATE observation, aeronef CASCADE")
        self.conn.execute("""
            UPDATE regle r SET threshold = v.threshold, version = 1
            FROM regle_version v WHERE v.code = r.code AND v.version = 1
        """)
        self.conn.execute("DELETE FROM regle_version WHERE version > 1")
        storage.import_records(self.conn, self.observations)

    def alertes(self):
        _, lignes = depot.lister_alertes(self.conn, "synthetic", limit=500)
        return sorted(({cle: ligne[cle] for cle in ("rule_code", "icao24", "triggered_at", "observed_value")}
                       for ligne in lignes), key=lambda a: (a["triggered_at"], a["icao24"], a["rule_code"]))

    def test_le_jeu_etalon_produit_exactement_les_alertes_attendues(self):
        bilan = moteur.evaluer(self.conn, "synthetic")
        self.assertEqual(bilan["horloge_reference"], ATTENDUES["horloge_reference"])
        self.assertEqual(bilan["aeronefs_evalues"], ATTENDUES["aeronefs"])
        self.assertEqual(self.alertes(), ATTENDUES["alertes"])
        self.assertEqual(bilan["alertes_creees"], len(ATTENDUES["alertes"]))

    def test_chaque_regle_se_declenche_au_moins_une_fois(self):
        bilan = moteur.evaluer(self.conn, "synthetic")
        self.assertTrue(all(nombre >= 1 for nombre in bilan["par_regle"].values()), bilan["par_regle"])

    def test_rejouer_ne_cree_aucun_doublon(self):
        premier = moteur.evaluer(self.conn, "synthetic")
        storage.import_records(self.conn, self.observations)       # réimport des mêmes données
        second = moteur.evaluer(self.conn, "synthetic")
        self.assertEqual(second["alertes_creees"], 0)
        self.assertEqual(second["alertes_deja_presentes"], premier["alertes_creees"])
        self.assertEqual(len(self.alertes()), len(ATTENDUES["alertes"]))

    def test_une_alerte_cite_sa_regle_et_ses_observations(self):
        moteur.evaluer(self.conn, "synthetic")
        _, lignes = depot.lister_alertes(self.conn, "synthetic", icao24="e00008", rule="R3")
        detail = depot.detail_alerte(self.conn, lignes[0]["id"])
        self.assertEqual((detail["rule_code"], detail["rule_version"], detail["threshold"]), ("R3", 1, 25))
        self.assertEqual([o["baro_altitude_m"] for o in detail["source_observations"]], [9000, 8600])
        self.assertEqual(detail["rule_parameters"], {"intervalle_max_s": 60})
        self.assertIsNone(depot.detail_alerte(self.conn, 0))

    def test_filtres_par_periode_aeronef_et_regle(self):
        moteur.evaluer(self.conn, "synthetic")
        from aerosafe.observations import timestamp
        total, _ = depot.lister_alertes(self.conn, "synthetic", rule="R2")
        self.assertEqual(total, 2)
        total, _ = depot.lister_alertes(self.conn, "synthetic", icao24="E0000C")
        self.assertEqual(total, 3)
        total, lignes = depot.lister_alertes(
            self.conn, "synthetic", start=timestamp("2026-11-20T10:14:00Z", "start"),
            end=timestamp("2026-11-20T10:15:00Z", "end"))
        self.assertEqual((total, {ligne["icao24"] for ligne in lignes}), (2, {"e0000c"}))
        self.assertEqual(depot.lister_alertes(self.conn, "opensky")[0], 0)
        with self.assertRaises(ValueError):
            depot.lister_alertes(self.conn, "synthetic", rule="R9")

    def test_modifier_un_seuil_cree_une_version_et_conserve_les_alertes(self):
        moteur.evaluer(self.conn, "synthetic")
        regle = depot.modifier_seuil(self.conn, "R3", 45)
        self.assertEqual((regle["threshold"], regle["version"]), (45, 2))
        # Les alertes existantes gardent le seuil et la version d'origine.
        _, anciennes = depot.lister_alertes(self.conn, "synthetic", rule="R3")
        self.assertEqual({(a["threshold"], a["rule_version"]) for a in anciennes}, {(25, 1)})
        # Seuil abaissé : de nouveaux événements apparaissent, marqués version 3.
        depot.modifier_seuil(self.conn, "R3", 20)
        bilan = moteur.evaluer(self.conn, "synthetic")
        self.assertGreaterEqual(bilan["par_regle"]["R3"], 1)
        _, toutes = depot.lister_alertes(self.conn, "synthetic", rule="R3")
        self.assertEqual({a["rule_version"] for a in toutes}, {1, 3})

    def test_seuils_invalides_refuses(self):
        for valeur in (0, -5, "12", True, None, float("inf")):
            with self.assertRaises(ValueError):
                depot.modifier_seuil(self.conn, "R1", valeur)
        with self.assertRaises(ValueError):
            depot.modifier_seuil(self.conn, "R5", 180)
        with self.assertRaises(ValueError):
            depot.modifier_seuil(self.conn, "R6", 10)

    def test_tableau_de_bord(self):
        moteur.evaluer(self.conn, "synthetic")
        synthese = depot.tableau_de_bord(self.conn, "synthetic")
        self.assertEqual(synthese["alerts_total"], 9)
        self.assertEqual(synthese["alerts_by_rule"], {"R1": 1, "R2": 2, "R3": 2, "R4": 2, "R5": 2})
        self.assertEqual(synthese["aircraft_with_alerts"], 7)
        self.assertEqual(synthese["top_aircraft"][0]["icao24"], "e0000c")
        self.assertEqual(depot.tableau_de_bord(self.conn, "opensky")["alerts_total"], 0)

    def test_source_sans_observation(self):
        bilan = moteur.evaluer(self.conn, "opensky")
        self.assertEqual((bilan["aeronefs_evalues"], bilan["alertes_creees"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
