"""Tests à sec de la recherche conjointe (E3 v25). Lancer : python3 -m unittest outils/test_recherche_conjointe.py -v"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import recherche_conjointe as rc  # noqa: E402


def avec(**k):
    c = rc.defaut(); c.update(k); return c


class A_Contraintes(unittest.TestCase):
    def test_le_defaut_est_la_finale_et_se_joue(self):
        self.assertEqual(rc.contraintes(rc.defaut()), [])
        self.assertEqual(rc.famille(rc.defaut()), 1)

    def test_combinaisons_refusees(self):
        self.assertTrue(rc.contraintes(avec(cascade=True)))                                  # cascade sans FA4
        self.assertTrue(rc.contraintes(avec(cascade=True, attention="fa4", cache="fp8_repare"), etape_k3_passee=True))
        self.assertTrue(rc.contraintes(avec(cache="fp8_repare", attention="fa4")))           # avant K3
        self.assertEqual(rc.contraintes(avec(cache="fp8_repare", attention="fa4"), etape_k3_passee=True), [])
        self.assertEqual(rc.contraintes(avec(lot_tokens=2048, sequences=128, spec_tokens=5)), [])  # 768 tokens par pas
        self.assertTrue(any("batched" in r for r in rc.contraintes(avec(lot_tokens=512, sequences=128, spec_tokens=5))))
        self.assertTrue(rc.contraintes(avec(seuil_long=4096)))
        self.assertTrue(rc.contraintes(avec(brouillon="mtp+suffixes")))                      # pas encore construit

    def test_famille_2(self):
        self.assertEqual(rc.famille(avec(agent="allege")), 2)
        self.assertTrue(rc.vers_service(avec(agent="allege"))["qualite_requise"])


class B_Service(unittest.TestCase):
    def test_f1_echeance_cascade(self):
        s = rc.vers_service(avec(f1_retention=32, echeance=True, cascade=True, attention="fa4", graphes="PIECEWISE"))
        a = " ".join(s["args"])
        self.assertIn("--prefix-cache-retention-interval 32", a)
        self.assertIn("--scheduling-policy priority", a)
        self.assertIn('"cudagraph_mode":"PIECEWISE"', a)
        self.assertIn('"flash_attn_version":4', a)
        self.assertEqual(s["env"], {"AGENT_CASCADE_PREFIXE": "1"})
        self.assertEqual(s["greffon"], rc.GREFFON_CASCADE)
        self.assertTrue(s["agent"]["PRIORITE_ECHEANCE"])
        self.assertTrue(s["rejeu_force_requis"])
        self.assertFalse(rc.vers_service(avec(f1_retention=32))["rejeu_force_requis"])

    def test_bloc_garde_toujours(self):
        self.assertIn('"disable_eagle_block_drop":true', " ".join(rc.vers_service(rc.defaut())["args"]))


class C_Recherche(unittest.TestCase):
    def test_tau(self):
        self.assertAlmostEqual(rc.tau(3), 3.4129, places=3)
        self.assertGreater(rc.tau(4), rc.tau(3)); self.assertLess(rc.tau(2), rc.tau(3))

    def test_plan_couvre_chaque_valeur(self):
        plan = rc.plan_fidelite_basse(16)
        self.assertEqual(len(plan), 16)
        for c in plan:
            self.assertEqual(rc.contraintes(c), [])
        for nom in ("spec_tokens", "graphes", "decoupes", "cascade", "attention"):
            self.assertEqual({c[nom] for c in plan}, {v for v in rc.PAR_NOM[nom].valeurs})

    def test_le_genou_du_lien_fixe_la_limite(self):
        """v26 : aujourd'hui, c'est le lien de l'hôte qui borne ; f1 n'y change presque rien, la place et le connecteur
        natif le repoussent, l'ordonnanceur à échéance coûte."""
        d = rc.predire(rc.defaut())
        self.assertAlmostEqual(d, 10_950, delta=400)                     # mesuré : 10 798 à 11 021
        self.assertLess(rc.predire(avec(f1_retention=32)), d * 1.02)
        self.assertGreater(rc.predire(avec(cache_gio=42.57)), d * 1.05)
        self.assertGreater(rc.predire(avec(connecteur="natif")), d * 1.04)
        self.assertLess(rc.predire(avec(echeance=True)), d)

    def test_service_place_connecteur_frontal(self):
        s = rc.vers_service(avec(cache_gio=42.57, connecteur="natif", frontal="deux_api", ids_tokens=True))
        a = " ".join(s["args"])
        self.assertIn("--kv-cache-memory-bytes 45708258816", a)
        self.assertIn("--api-server-count 2", a)
        self.assertEqual(s["env"]["VLLM_USE_SIMPLE_KV_OFFLOAD"], "0")
        self.assertEqual(s["machine"]["shm_gio_min"], 420)
        self.assertTrue(s["agent"]["IDS_TOKENS"])
        self.assertNotIn("--kv-cache-memory-bytes", " ".join(rc.vers_service(rc.defaut())["args"]))

    def test_le_residu_apprend(self):
        c = rc.defaut()
        h = [{"combinaison": c, "prediction": 12_000.0, "mesure": 10_800.0}]
        m, s = rc.residu(c, h)
        self.assertLess(m, 0.96); self.assertLess(s, 0.15)
        m2, _ = rc.residu(avec(cascade=True, attention="fa4", sequences=128), h)
        self.assertGreater(m2, m)        # une combinaison éloignée hérite moins de la mesure

    def test_choisir_reste_dans_la_famille_1_et_evite_le_deja_vu(self):
        h = [{"combinaison": rc.defaut(), "prediction": 12_455.0, "mesure": 10_798.0}]
        c, _ = rc.choisir_suivante(h, n_candidats=40)
        self.assertEqual(rc.famille(c), 1)
        self.assertNotEqual(c, rc.defaut())
        self.assertEqual(rc.contraintes(c), [])

    def test_arret(self):
        self.assertFalse(rc.arreter([10_000, 11_000]))
        self.assertTrue(rc.arreter([12_000, 12_100, 12_150]))
        self.assertFalse(rc.arreter([12_000, 12_100, 12_500]))


if __name__ == "__main__":
    unittest.main()
