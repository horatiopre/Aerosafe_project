"""Tests unitaires des règles R1 à R5 : aucun accès à la base.

Pour chaque règle, les quatre cas du cahier des charges :
sans déclenchement, au-dessus du seuil, exactement au seuil, donnée manquante.
"""
import unittest
from datetime import datetime, timedelta, timezone
from regles import calculs

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)


def etat(identifiant, seconde, altitude=1000.0, vitesse=200.0, route=90.0, position=True, contact=None):
    """Fabrique un état d'aéronef `seconde` secondes après T0."""
    instant = T0 + timedelta(seconds=seconde)
    return {
        "id": identifiant, "icao24": "abc123", "callsign": "TEST01",
        "position_time": instant if position else None,
        "last_contact": T0 + timedelta(seconds=contact if contact is not None else seconde),
        "latitude_deg": 48.0 if position else None,
        "longitude_deg": 2.0 if position else None,
        "baro_altitude_m": altitude, "velocity_mps": vitesse, "true_track_deg": route,
    }


class EcartCirculaire(unittest.TestCase):
    def test_passage_par_le_nord(self):
        self.assertEqual(calculs.ecart_circulaire(359, 1), 2)
        self.assertEqual(calculs.ecart_circulaire(1, 359), 2)

    def test_cas_simples_et_demi_tour(self):
        self.assertEqual(calculs.ecart_circulaire(10, 100), 90)
        self.assertEqual(calculs.ecart_circulaire(90, 270), 180)
        self.assertEqual(calculs.ecart_circulaire(45, 45), 0)
        self.assertEqual(calculs.ecart_circulaire(0, 181), 179)


class R1ContactPerdu(unittest.TestCase):
    def horloge(self, secondes):
        return T0 + timedelta(seconds=secondes)

    def test_contact_recent_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r1([etat(1, 0)], self.horloge(120), 300), [])

    def test_retard_au_dessus_du_seuil(self):
        resultat = calculs.evaluer_r1([etat(1, 0), etat(2, 10)], self.horloge(410), 300)
        self.assertEqual(len(resultat), 1)
        self.assertEqual(resultat[0].valeur, 400)
        self.assertEqual(resultat[0].observations, (2,))
        self.assertEqual(resultat[0].instant, T0 + timedelta(seconds=310))

    def test_exactement_au_seuil_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r1([etat(1, 0)], self.horloge(300), 300), [])

    def test_aucune_observation_et_aeronef_sorti_du_suivi(self):
        self.assertEqual(calculs.evaluer_r1([], self.horloge(999), 300), [])
        self.assertEqual(calculs.evaluer_r1([etat(1, 0)], self.horloge(7200), 300, fenetre_max_s=3600), [])


class R2PositionAncienne(unittest.TestCase):
    def test_position_a_jour_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r2([etat(1, 0), etat(2, 10)], 60), [])

    def test_position_figee_alors_que_le_contact_continue(self):
        etats = [etat(1, 0), etat(2, 100, position=False), etat(3, 200, position=False)]
        resultat = calculs.evaluer_r2(etats, 60)
        self.assertEqual(len(resultat), 1)
        self.assertEqual(resultat[0].valeur, 200)
        self.assertEqual(resultat[0].observations, (1,))
        self.assertEqual(resultat[0].instant, T0 + timedelta(seconds=60))

    def test_exactement_au_seuil_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r2([etat(1, 0), etat(2, 60, position=False)], 60), [])

    def test_aucune_position_valide(self):
        etats = [etat(1, 0, position=False), etat(2, 90, position=False)]
        resultat = calculs.evaluer_r2(etats, 60)
        self.assertEqual(len(resultat), 1)
        self.assertEqual(resultat[0].valeur, 90)
        self.assertIn("Aucune position valide", resultat[0].message)

    def test_reste_distincte_de_r1(self):
        # L'aéronef disparaît : contact et position s'arrêtent ensemble.
        etats = [etat(1, 0), etat(2, 10)]
        self.assertEqual(calculs.evaluer_r2(etats, 60), [])
        self.assertEqual(len(calculs.evaluer_r1(etats, T0 + timedelta(seconds=1000), 300)), 1)


class R3VariationAltitude(unittest.TestCase):
    def test_variation_faible_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r3([etat(1, 0, altitude=1000), etat(2, 10, altitude=1100)], 25), [])

    def test_au_dessus_du_seuil(self):
        resultat = calculs.evaluer_r3([etat(1, 0, altitude=1000), etat(2, 10, altitude=600)], 25)
        self.assertEqual([(d.valeur, d.observations) for d in resultat], [(40.0, (1, 2))])
        self.assertIn("-400 m en 10 s", resultat[0].message)

    def test_exactement_au_seuil_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r3([etat(1, 0, altitude=1000), etat(2, 10, altitude=750)], 25), [])

    def test_altitude_manquante_non_remplacee_par_zero(self):
        # Si None valait 0, on verrait une chute de 1000 m puis une remontée : deux alertes.
        etats = [etat(1, 0, altitude=1000), etat(2, 10, altitude=None), etat(3, 20, altitude=1050)]
        self.assertEqual(calculs.evaluer_r3(etats, 25), [])

    def test_intervalle_trop_long_ou_nul(self):
        self.assertEqual(calculs.evaluer_r3([etat(1, 0, altitude=1000), etat(2, 120, altitude=9000)], 25, 60), [])
        # Même heure de position : un seul point est gardé, aucune division par zéro.
        self.assertEqual(calculs.evaluer_r3([etat(1, 0, altitude=1000), etat(2, 0, altitude=9000, contact=5)], 25), [])

    def test_donnees_dans_le_desordre(self):
        etats = [etat(2, 10, altitude=600), etat(1, 0, altitude=1000)]
        self.assertEqual(len(calculs.evaluer_r3(etats, 25)), 1)


class R4VariationVitesse(unittest.TestCase):
    def test_variation_faible_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r4([etat(1, 0, vitesse=200), etat(2, 10, vitesse=210)], 5), [])

    def test_au_dessus_du_seuil(self):
        resultat = calculs.evaluer_r4([etat(1, 0, vitesse=200), etat(2, 10, vitesse=280)], 5)
        self.assertEqual([d.valeur for d in resultat], [8.0])

    def test_exactement_au_seuil_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r4([etat(1, 0, vitesse=200), etat(2, 10, vitesse=150)], 5), [])

    def test_vitesse_manquante(self):
        etats = [etat(1, 0, vitesse=200), etat(2, 10, vitesse=None), etat(3, 20, vitesse=210)]
        self.assertEqual(calculs.evaluer_r4(etats, 5), [])


class R5ChangementDirection(unittest.TestCase):
    def test_virage_leger_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r5([etat(1, 0, route=90), etat(2, 10, route=120)], 90), [])

    def test_au_dessus_du_seuil(self):
        resultat = calculs.evaluer_r5([etat(1, 0, route=359), etat(2, 10, route=120)], 90)
        self.assertEqual([d.valeur for d in resultat], [121.0])

    def test_exactement_au_seuil_sans_alerte(self):
        self.assertEqual(calculs.evaluer_r5([etat(1, 0, route=120), etat(2, 10, route=210)], 90), [])

    def test_passage_de_359_a_1_dans_les_deux_sens(self):
        self.assertEqual(calculs.evaluer_r5([etat(1, 0, route=359), etat(2, 10, route=1)], 90), [])
        self.assertEqual(calculs.evaluer_r5([etat(1, 0, route=1), etat(2, 10, route=359)], 90), [])

    def test_route_ou_vitesse_manquante(self):
        etats = [etat(1, 0, route=0), etat(2, 10, route=None), etat(3, 20, route=10)]
        self.assertEqual(calculs.evaluer_r5(etats, 90), [])
        etats = [etat(1, 0, route=0, vitesse=None), etat(2, 10, route=180)]
        self.assertEqual(calculs.evaluer_r5(etats, 90), [])

    def test_roulage_au_sol_ignore(self):
        etats = [etat(1, 0, route=0, vitesse=8), etat(2, 10, route=180, vitesse=8)]
        self.assertEqual(calculs.evaluer_r5(etats, 90), [])


class ToutesLesRegles(unittest.TestCase):
    REGLES = {
        "R1": {"threshold": 300, "parameters": {"fenetre_max_s": 3600}},
        "R2": {"threshold": 60, "parameters": {}},
        "R3": {"threshold": 25, "parameters": {"intervalle_max_s": 60}},
        "R4": {"threshold": 5, "parameters": {"intervalle_max_s": 60}},
        "R5": {"threshold": 90, "parameters": {"intervalle_max_s": 30, "vitesse_min_mps": 30}},
    }

    def test_vol_normal_sans_alerte(self):
        etats = [etat(i, i * 10, altitude=1000 + i * 50) for i in range(1, 30)]
        self.assertEqual(calculs.evaluer_aeronef(etats, T0 + timedelta(seconds=300), self.REGLES), [])

    def test_plusieurs_regles_sur_le_meme_aeronef(self):
        etats = [etat(1, 0), etat(2, 10, altitude=400, vitesse=290, route=270)]
        codes = [d.regle for d in calculs.evaluer_aeronef(etats, T0 + timedelta(seconds=10), self.REGLES)]
        self.assertEqual(codes, ["R3", "R4", "R5"])


if __name__ == "__main__":
    unittest.main()
