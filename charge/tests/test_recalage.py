"""Le recalage du rejeu sur les robots (banc/plan-optimisation.md § 1.3) : les quatre critères écrits d'avance, sur des
marches rejouées fabriquées à la main, réparties sur deux séances (les deux machines de R1).

  python3 -m unittest charge.tests.test_recalage
"""
import json
import os
import tempfile
import unittest

from charge import recalage

REF = {"criteres": {"ecart_limite_max": 0.03, "classement": ["a", "b"], "acceptation_points": 0.01, "recalcules_ecart_max": 0.05},
       "configurations": {
           "lent": {"limite": 6200.0, "acceptation": None, "paliers": [
               {"debit_par_min": 95.0, "valide": True, "tour_p95_s": 9.0, "premier_token_p99_s": 0.9, "recalcules_par_appel": 200.0},
               {"debit_par_min": 114.0, "valide": False, "tour_p95_s": 11.0, "premier_token_p99_s": 1.4, "recalcules_par_appel": 200.0}]},
           "rapide": {"limite": 10000.0, "acceptation": 0.80, "paliers": [
               {"debit_par_min": 154.0, "valide": True, "tour_p95_s": 5.0, "premier_token_p99_s": 1.0, "recalcules_par_appel": 250.0},
               {"debit_par_min": 180.0, "valide": False, "tour_p95_s": 9.0, "premier_token_p99_s": 3.0, "recalcules_par_appel": 270.0}]}}}


def palier(debit, valide, p95, ttft, entree, cache):
    return {"paliers": [{"debit_par_min": debit, "valide": valide, "tours": {"p95_s": p95}, "premier_token": {"p99_observe_s": ttft},
                         "tokens": {"entree_moy": entree, "cache_moy": cache}, "conditions": {"tour_p95": p95 < 10}}]}


def marche(s, nom, paliers, acceptation=None):
    d = os.path.join(s, nom)
    for p in paliers:
        q = os.path.join(d, f"p{int(p['paliers'][0]['debit_par_min'])}")
        os.makedirs(q)
        json.dump(p, open(os.path.join(q, "rapport.json"), "w"))
    if acceptation is not None:
        json.dump({"acceptation": acceptation}, open(os.path.join(d, "spec.json"), "w"))


class TestRecalage(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ref = os.path.join(self.d, "ref.json")
        json.dump(REF, open(self.ref, "w"))
        self.a, self.b = os.path.join(self.d, "a"), os.path.join(self.d, "b")

    def jouer(self, lent_haut_p95=11.0, rapide_acc=0.805, rapide_recalc=250.0):
        # lent : 95 validé 9 s, 114 rejeté 11 s : 10 s franchis à 6 270 /h (référence 6 200 : +1,1 %)
        marche(self.a, "m1-lent", [palier(95.0, True, 9.0, 0.9, 6400, 6200), palier(114.0, False, lent_haut_p95, 1.4, 6400, 6200)])
        marche(self.b, "m1-rapide", [palier(154.0, True, 5.0, 1.0, 6400, 6400 - rapide_recalc), palier(180.0, False, 9.0, 3.0, 6400, 6130)],
               rapide_acc)
        return recalage.comparer([self.a, self.b], self.ref)

    def test_tout_tient(self):
        r = self.jouer()
        self.assertTrue(r["complet"])
        self.assertEqual(r["classement"]["rejeu"], ["lent", "rapide"])
        self.assertTrue(r["tenu"], json.dumps(r, indent=1))

    def test_ecart_de_limite_au_dela_de_3_pour_cent(self):
        r = self.jouer(lent_haut_p95=10.2)    # franchissement plus haut : 6 650 contre 6 200 (+7 %)
        self.assertFalse(r["configurations"]["lent"]["limite_tenue"])
        self.assertFalse(r["tenu"])

    def test_acceptation_a_un_point(self):
        self.assertFalse(self.jouer(rapide_acc=0.785)["configurations"]["rapide"]["acceptation_tenue"])

    def test_tokens_recalcules_a_5_pour_cent(self):
        r = self.jouer(rapide_recalc=270.0)   # 270 contre 250 au premier palier : +8 %
        self.assertFalse(r["configurations"]["rapide"]["recalcules_tenus"])

    def test_une_configuration_sans_reference(self):
        marche(self.a, "m1-lent", [palier(95.0, True, 9.0, 0.9, 6400, 6200), palier(114.0, False, 11.0, 1.4, 6400, 6200)])
        marche(self.b, "m1-rapide", [palier(154.0, True, 5.0, 1.0, 6400, 6150), palier(180.0, False, 9.0, 3.0, 6400, 6130)], 0.805)
        marche(self.b, "m3-retention", [palier(154.0, True, 4.0, 0.8, 6400, 6200), palier(180.0, True, 6.0, 1.5, 6400, 6200)])
        r = recalage.comparer([self.a, self.b], self.ref)
        self.assertEqual(r["sans_reference"]["retention"]["limite"], 180 * 60)
        self.assertIn("retention", recalage.ligne(r))

    def test_une_seule_machine_pas_de_classement(self):
        marche(self.a, "m1-lent", [palier(95.0, True, 9.0, 0.9, 6400, 6200), palier(114.0, False, 11.0, 1.4, 6400, 6200)])
        r = recalage.comparer([self.a], self.ref)
        self.assertFalse(r["complet"])
        self.assertIsNone(r["classement"])
        self.assertIn("à faire avec l'autre machine", recalage.ligne(r))


if __name__ == "__main__":
    unittest.main()
