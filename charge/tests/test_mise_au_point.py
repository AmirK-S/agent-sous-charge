"""Les règles de la mise au point de la v9 (charge/mise_au_point.py), écrites avant la séance, une par test."""
import json
import os
import shutil
import tempfile
import unittest

from charge import mise_au_point as m
from charge.tests.test_campagne_v9 import calme

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def jouer(regle_valide, montee=m.MONTEE, pas=m.PAS):
    """Déroule la montée avec un service qui valide tout débit tel que regle_valide(d)."""
    joues = []
    while (d := m.suivant(joues, montee, pas)) is not None:
        joues.append((d, "valide" if regle_valide(d) else "rejete"))
    return joues


class TestMontee(unittest.TestCase):
    def test_montee_puis_affinage_par_5_pc(self):
        j = jouer(lambda d: d <= 470)
        self.assertEqual([d for d, _ in j], [300, 360, 430, 520, 452, 475])
        g = m.genou(j)
        self.assertEqual((g["genou"], g["rejet_au_dessus"], g["forme"]), (452, 475, "valeur"))

    def test_affinage_s_arrete_au_rejet_de_la_montee(self):
        j = jouer(lambda d: d < 520)
        self.assertEqual([d for d, _ in j], [300, 360, 430, 520, 452, 475, 499])
        self.assertEqual(m.genou(j)["genou"], 499)
        self.assertEqual(m.genou(j)["rejet_au_dessus"], 520)

    def test_toute_la_montee_passe(self):
        j = jouer(lambda d: True)
        self.assertEqual([d for d, _ in j], list(m.MONTEE))
        self.assertEqual((m.genou(j)["genou"], m.genou(j)["forme"]), (740, "au moins"))

    def test_premier_palier_rejete_descente(self):
        j = jouer(lambda d: d <= 260)
        self.assertEqual([d for d, _ in j], [300, 286, 272, 259])
        self.assertEqual((m.genou(j)["genou"], m.genou(j)["rejet_au_dessus"]), (259, 272))

    def test_rien_ne_passe(self):
        j = jouer(lambda d: False)
        self.assertEqual(len(j), 1 + m.MAX_DESCENTE)
        self.assertEqual((m.genou(j)["genou"], m.genou(j)["forme"]), (None, "moins de"))

    def test_instrument_compte_comme_rejete(self):
        j = [(300, "valide"), (360, "instrument")]
        self.assertEqual(m.suivant(j), 315)

    def test_coupe_faute_de_temps(self):
        g = m.genou([(300, "valide"), (360, "valide")])
        self.assertEqual(g["genou"], 360)
        self.assertTrue(g["forme"].startswith("inachevé"))

    def test_lire_grille_garde_la_derniere_tentative(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "grille.txt")
        open(p, "w").write("300 p300 valide\n360 p360 instrument\n360 p360-r1 valide\n430 p430 rejete\n")
        self.assertEqual(m.lire_grille(p), [(300, "valide"), (360, "valide"), (430, "rejete")])
        shutil.rmtree(d)


class TestCorrige(unittest.TestCase):
    def test_au_genou_puis_plus_5(self):
        self.assertEqual(m.suivant_corrige([], 452), 452)
        self.assertEqual(m.suivant_corrige([(452, "valide")], 452), 475)
        self.assertIsNone(m.suivant_corrige([(452, "valide"), (475, "valide")], 452))
        self.assertIsNone(m.suivant_corrige([(452, "rejete")], 452))

    def test_continuer_jusqu_au_rejet(self):
        j = [(452, "valide"), (475, "valide")]
        self.assertEqual(m.suivant_corrige(j, 452, continuer=True), 499)
        j += [(499, "valide"), (524, "rejete")]
        self.assertIsNone(m.suivant_corrige(j, 452, continuer=True))
        self.assertEqual(m.genou_corrige(j, 452)["genou"], 499)


class TestDecision(unittest.TestCase):
    Q = {"communs": 180, "ecart_points": -0.56}

    def test_retenu_gain_et_qualite(self):
        d = m.decision({"genou": 452}, {"genou": 475}, self.Q, 180, True)
        self.assertEqual((d["gabarit"], d["L_FINALE"], d["genou_retenu"]), ("corrige", 451, 475))
        self.assertEqual(d["grille_v9"][3], 451)

    def test_gain_insuffisant(self):
        d = m.decision({"genou": 452}, {"genou": 452}, self.Q, 180, True)
        self.assertEqual((d["gabarit"], d["L_FINALE"]), ("actuel", 429))

    def test_qualite_perdue(self):
        d = m.decision({"genou": 452}, {"genou": 475}, {"communs": 180, "ecart_points": -1.11}, 180, True)
        self.assertEqual(d["gabarit"], "actuel")
        self.assertIn("qualité -1.11 points", " ".join(d["pourquoi_pas_corrige"]))

    def test_un_point_juste_tient(self):
        self.assertEqual(m.decision({"genou": 452}, {"genou": 475}, {"communs": 180, "ecart_points": -1.0}, 180, True)["gabarit"], "corrige")

    def test_qualite_non_mesuree_ou_gabarit_inactif(self):
        self.assertEqual(m.decision({"genou": 452}, {"genou": 475}, None, 180, True)["gabarit"], "actuel")
        self.assertEqual(m.decision({"genou": 452}, {"genou": 475}, {"communs": 100, "ecart_points": 0.0}, 180, True)["gabarit"], "actuel")
        self.assertEqual(m.decision({"genou": 452}, {"genou": 475}, self.Q, 180, False)["gabarit"], "actuel")
        self.assertEqual(m.decision({"genou": 452}, {"genou": 475}, self.Q, 180, None)["gabarit"], "actuel")

    def test_pas_de_genou(self):
        d = m.decision({"genou": None}, None, None, 180, None)
        self.assertIsNone(d["L_FINALE"])

    def test_empreintes_des_gabarits(self):
        import hashlib
        for nom, (f, h) in m.GABARITS.items():
            self.assertEqual(hashlib.sha256(open(os.path.join(RACINE, f), "rb").read()).hexdigest(), h, nom)


class TestQualiteEtInscription(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_qualite_appariee_sur_les_passages_communs(self):
        a = calme(os.path.join(self.d, "enreg"), [(f"S1-t{k}#{k}", f"S1-t{k}", "S1", k % 3 != 0, 0) for k in range(10)])
        c = calme(os.path.join(self.d, "corr"), [(f"S1-t{k}#{k}", f"S1-t{k}", "S1", k % 3 != 1, 0) for k in range(6)])
        q = m.qualite_appariee(c, a)
        self.assertEqual((q["communs"], q["corrige"], q["actuel_enregistrement"]), (6, 6, 10))
        self.assertEqual((q["reussies_corrige"], q["reussies_actuel"]), (4, 4))

    def test_inscrire(self):
        s = os.path.join(self.d, "seance"); os.makedirs(s)
        p = os.path.join(self.d, "PROTOCOLE.md")
        # le protocole du dépôt, ramené à « à remplir » (17/11 : la mise au point y a inscrit ses valeurs)
        import re
        t = open(os.path.join(RACINE, "banc", "PROTOCOLE.md")).read()
        t = re.sub(r"`L_FINALE = [^`]*`", "`L_FINALE = A_REMPLIR`", t)
        t = re.sub(r"`GABARIT_26 = [^`]*`", "`GABARIT_26 = A_REMPLIR`", t)
        open(p, "w").write(t)
        avant = open(p).read()
        d = m.decision({"genou": 452, "joues": [[452, "valide"]]}, {"genou": 475}, {"communs": 180, "ecart_points": 0.0}, 180, True)
        json.dump(d, open(os.path.join(s, "mise-au-point.json"), "w"))
        r = m.inscrire(s, p)
        apres = open(p).read()
        self.assertIn("`L_FINALE = 451`", apres)
        self.assertIn("`GABARIT_26 = corrige`", apres)
        self.assertEqual(apres.replace("`L_FINALE = 451`", "`L_FINALE = A_REMPLIR`").replace("`GABARIT_26 = corrige`", "`GABARIT_26 = A_REMPLIR`"), avant)
        self.assertTrue(os.path.exists(r["provenance"]))
        from charge.campagne_v9 import lire_gabarit, lire_l_finale
        self.assertEqual((lire_l_finale(p), lire_gabarit(p)), ("451", "corrige"))
        # une deuxième fois : déjà là ; une autre valeur : refus sans --forcer
        m.inscrire(s, p)
        d["L_FINALE"] = 430
        json.dump(d, open(os.path.join(s, "mise-au-point.json"), "w"))
        with self.assertRaises(SystemExit):
            m.inscrire(s, p)
        m.inscrire(s, p, forcer=True)
        self.assertIn("`L_FINALE = 430`", open(p).read())

    def test_decision_seance_lit_le_pas_de_la_seance(self):
        s = os.path.join(self.d, "seance")
        for x in ("temoin", "corrige"):
            os.makedirs(os.path.join(s, x))
        json.dump({"montee": [60, 120, 240], "pas": 1.25, "max_descente": 4}, open(os.path.join(s, "regle-montee.json"), "w"))
        open(os.path.join(s, "temoin", "grille.txt"), "w").write("60 p60 valide\n120 p120 valide\n240 p240 rejete\n150 p150 rejete\n")
        open(os.path.join(s, "corrige", "grille.txt"), "w").write("120 p120 valide\n150 p150 valide\n")
        d = m.decision_seance(s, 6)
        self.assertEqual((d["genou_temoin"], d["genou_corrige"], d["gain_au_genou"]), (120, 150, 0.25))

    def test_inscrire_refuse_sans_l(self):
        s = os.path.join(self.d, "seance"); os.makedirs(s)
        json.dump(m.decision({"genou": None}, None, None, 180, None), open(os.path.join(s, "mise-au-point.json"), "w"))
        with self.assertRaises(SystemExit):
            m.inscrire(s, os.path.join(RACINE, "banc", "PROTOCOLE.md"))


if __name__ == "__main__":
    unittest.main()
