"""Tests à sec du banc des pas (E3 v25). Lancer : python3 -m unittest outils/test_banc_des_pas.py -v"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import banc_des_pas as bp  # noqa: E402

CH = list(range(10, 20))


class A_Prompts(unittest.TestCase):
    def test_le_sel_garde_le_prefixe_commun_et_rend_unique(self):
        p = list(range(6_300))
        a, b = bp.saler(p, 1, CH), bp.saler(p, 2, CH)
        self.assertEqual(a[:bp.PREFIXE_COMMUN], p[:bp.PREFIXE_COMMUN])
        self.assertNotEqual(a[bp.PREFIXE_COMMUN:bp.PREFIXE_COMMUN + 5], b[bp.PREFIXE_COMMUN:bp.PREFIXE_COMMUN + 5])
        self.assertEqual(len(a), len(p) + 5)

    def test_la_queue_neuve(self):
        p = list(range(6_300))
        q = bp.remplacer_queue(p, 7, CH, 512)
        self.assertEqual(q[:6_300 - 512], p[:6_300 - 512])
        self.assertEqual(q[-512:], p[-512:])


class B_Calage(unittest.TestCase):
    def test_moindres_carres(self):
        a, b = bp.moindres_carres([1, 2, 3, 4], [1.5, 2.5, 3.5, 4.5])
        self.assertAlmostEqual(a, 0.5); self.assertAlmostEqual(b, 1.0)

    def test_la_carte_jouet_est_retrouvee(self):
        base = [list(range(1000, 1000 + bp.PREFIXE_COMMUN)) + [7_000 + i] * 700 for i in range(96)]
        moteur = bp.MoteurSimule(a=0.012, b=0.0006, tau=3.8, k_pre=1.8)
        cal = bp.caler(bp.mesurer(moteur, base, CH, lots=(1, 8, 32, 64), neufs=(1024, 2048, 4096), reps=1))
        self.assertAlmostEqual(cal["pas"][0], 0.012, delta=0.0015)
        self.assertAlmostEqual(cal["pas"][1], 0.0006, delta=0.00005)
        self.assertAlmostEqual(cal["tau"], 3.8, delta=0.05)
        self.assertAlmostEqual(cal["k_pre"], 1.8, delta=0.1)
        self.assertGreater(bp.predire(cal), bp.predire(dict(cal, k_pre=2.55)))

    def test_a_sec(self):
        self.assertEqual(bp.main(["a-sec"]), 0)


if __name__ == "__main__":
    unittest.main()
