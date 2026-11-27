"""Tests de outils/analyse_phase2.py sur des données fabriquées (aucun fichier de séance) :

  python3 -m unittest charge.tests.test_analyse_phase2
"""
import datetime
import json
import os
import tempfile
import unittest

from outils import analyse_phase2 as ap

T0 = 1_795_319_487.0   # 22/11/2026 03:51:27 UTC


def iterations(n, periode_s, ms, gen_req, ctx_req=0, ctx_tok=0, t0=T0):
    return [{"t": t0 + i * periode_s, "n": i, "ctx_req": ctx_req, "ctx_tok": ctx_tok, "gen_req": gen_req,
             "gen_tok": gen_req * 4, "ms": ms, "factice": False, "kv_pc": 0.1} for i in range(n)]


class TestCalcul(unittest.TestCase):
    def test_quantile(self):
        self.assertEqual(ap.quantile([3, 1, 2], .5), 2)
        self.assertAlmostEqual(ap.quantile([0, 10], .95), 9.5)
        self.assertIsNone(ap.quantile([], .5))

    def test_mco_retrouve_les_coefficients(self):
        X = [[1.0, a, b] for a in range(10) for b in range(5)]
        y = [2.0 + 0.5 * r[1] - 3.0 * r[2] for r in X]
        c = ap.mco(X, y)
        for v, w in zip(c, (2.0, 0.5, -3.0)):
            self.assertAlmostEqual(v, w, places=9)
        self.assertAlmostEqual(ap.r2(X, y, c), 1.0)

    def test_mco_singulier(self):
        with self.assertRaises(ValueError):
            ap.mco([[1.0, 2.0], [1.0, 2.0], [1.0, 2.0]], [1, 2, 3])


class TestPas(unittest.TestCase):
    def test_pas_et_droite(self):
        # période = 10 ms + 0,5 ms par requête en décodage + 4 ms par requête en préremplissage
        L, t = [], T0
        for i in range(400):
            g, c = 10 + i % 30, i % 3
            t += (10 + 0.5 * g + 4 * c) / 1000
            L.append({"t": t, "ctx_req": c, "ctx_tok": 100 * c, "gen_req": g, "gen_tok": 4 * g, "ms": 5.0, "factice": False})
        L.append({"t": T0 + 1, "ctx_req": 0, "ctx_tok": 0, "gen_req": 0, "gen_tok": 0, "ms": 999, "factice": True})
        r = ap.pas(L, T0, t + 1)
        d = r["droite_periode_ms"]
        self.assertAlmostEqual(d["fixe"], 10.0, places=1)
        self.assertAlmostEqual(d["par_requete_en_decodage"], 0.5, places=2)
        self.assertAlmostEqual(d["par_requete_en_prefill"], 4.0, places=1)
        self.assertEqual(r["pas"], 400)               # le pas factice est écarté
        self.assertEqual(r["jetons_programmes_par_requete_en_decodage"], 4.0)
        self.assertEqual(r["attente_ms"]["p50"], 5.0)
        self.assertIn("decodage_pur", r)

    def test_fenetre_respectee(self):
        L = iterations(100, 0.02, 1.0, 10)
        r = ap.pas(L, T0 + 0.5, T0 + 1.5)
        self.assertEqual(r["pas"], 50)
        self.assertEqual(r["pas_par_s"], 50.0)

    def test_trop_peu_de_pas(self):
        self.assertEqual(ap.pas(iterations(5, 0.02, 1.0, 10), T0, T0 + 1), {"pas": 5})

    def test_recoupement(self):
        # deux moteurs qui attendent chacun la moitié du temps, en même temps
        a = [{"t": T0 + i + 0.5, "ms": 500.0} for i in range(10)]
        b = [{"t": T0 + i + 0.5, "ms": 500.0} for i in range(10)]
        r = ap.recoupement({1: a, 2: b}, T0, T0 + 10)
        self.assertAlmostEqual(r["au_moins_un"], 0.5, places=2)
        self.assertAlmostEqual(r["au_moins_deux"], 0.5, places=2)
        r = ap.recoupement({1: a}, T0, T0 + 10)
        self.assertEqual(r["au_moins_deux"], 0.0)

    def test_recoupement_bord_droit(self):
        # une attente sur [9, 11] dans une fenêtre [0, 10] compte pour 10 % (coupée à la borne)
        r = ap.recoupement({1: [{"t": T0 + 11, "ms": 2000.0}]}, T0, T0 + 10)
        self.assertAlmostEqual(r["au_moins_un"], 0.1, places=3)

    def test_tranches(self):
        L = iterations(300, 0.1, 1.0, 7)
        r = ap.pas_par_tranche(L, T0, T0 + 30, tranche=10)
        self.assertEqual(len(r), 3)
        self.assertEqual(r[0]["periode_p50_ms"], 100.0)
        self.assertEqual(r[0]["requetes_en_decodage"], 7)


class TestJournaux(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def _f(self, nom, texte):
        p = os.path.join(self.d, nom)
        with open(p, "w") as f:
            f.write(texte)
        return p

    def test_graphes(self):
        def ligne(h, jetons, mode, n):
            return (f"(APIServer pid=1) INFO 11-22 {h} [cuda_graph.py:123] | {jetons}             | {jetons}           "
                    f"| 0            | {mode}    | {n}     |\n")
        texte = ("(APIServer pid=1) INFO 11-22 03:51:50 [cuda_graph.py:123] **CUDAGraph Stats:**\n"
                 + ligne("03:51:50", 100, "PIECEWISE", 3) + ligne("03:51:50", 700, "NONE", 2) + ligne("03:51:50", 40, "FULL", 5)
                 + ligne("03:51:30", 40, "FULL", 50)        # tableau qui couvre du temps avant la fenêtre : exclu
                 + ligne("03:59:00", 40, "FULL", 50))       # après la fenêtre : exclu
        r = ap.graphes(self._f("vllm.log", texte), T0, T0 + 120, 2026)
        self.assertEqual(r["par_mode"], {"PIECEWISE": 3, "NONE": 2, "FULL": 5})
        self.assertEqual(r["pas"], 10)
        self.assertEqual(r["jetons_moyens"]["NONE"], 700.0)

    def test_cpu_fils(self):
        P = [{"t": T0 + i, "etiquette": "x", "machine": {"cpu_pc": 5.0},
              "procs": [{"nom": "moteur_1", "pid": 42, "cpu": 90.0, "ctx_forcees": 3,
                         "par_fil": [["VLLM::EngineCor:42", 0.8], ["VLLM::EngineCor:43", 0.1]]}]} for i in range(10)]
        P.append({"t": T0 + 1, "etiquette": "autre", "machine": {}, "procs": []})
        r = ap.cpu_fils(P, T0, T0 + 10, etiquette="x")
        self.assertEqual(r["releves"], 10)
        p = r["processus"]["moteur_1"]
        self.assertEqual(p["fils_s_par_s"]["VLLM::EngineCor (principal)"], 0.8)
        self.assertEqual(p["fils_s_par_s"]["VLLM::EngineCor"], 0.1)
        self.assertEqual(p["cpu_pc"], 90.0)

    def test_cgroupe(self):
        L = [{"t": T0, "usage_usec": 0, "nr_periods": 0, "nr_throttled": 0, "throttled_usec": 0, "quota_coeurs": 26.88},
             {"t": T0 + 10, "usage_usec": 60_000_000, "nr_periods": 100, "nr_throttled": 2, "throttled_usec": 500_000, "quota_coeurs": 26.88}]
        r = ap.cgroupe(L, T0, T0 + 11)
        self.assertEqual(r["coeurs_consommes"], 6.0)
        self.assertEqual(r["periodes_bridees"], 2)
        self.assertEqual(r["bride_s"], 0.5)

    def test_carte(self):
        def h(s):
            return datetime.datetime.fromtimestamp(T0 + s, datetime.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]
        texte = "# timestamp,utilization.gpu,...\n" + "".join(
            f"{h(s)}, {u}, 40, {w}, 1980, 78000, 50\n" for s, u, w in ((1, 100, 670), (2, 50, 450), (3, 0, 100)))
        smi = ap.lire_smi(self._f("smi.csv", texte + "ligne illisible\n"))
        self.assertEqual(len(smi), 3)
        r = ap.carte(smi, T0, T0 + 2.5)
        self.assertEqual(r["releves"], 2)
        self.assertEqual(r["utilisation_pc"], 75.0)
        self.assertEqual(r["part_releves_a_99_pc_ou_plus"], 0.5)
        self.assertEqual(r["puissance_w"], 560.0)

    def test_files(self):
        def rel(t, en_cours, attente, n_file, s_file):
            return {"t": t, "i": 1, "g": {"en_cours": en_cours, "en_attente": attente, "kv": 0.1, "preemptions": 0},
                    "h": {"file": [s_file, n_file, []]}}
        L = [rel(T0, 10, 0, 100, 1.0), rel(T0 + 1, 20, 4, 110, 3.0)]
        r = ap.files(L, T0, T0 + 2)["1"]
        self.assertEqual(r["en_cours"]["max"], 20)
        self.assertEqual(r["en_attente"]["moyenne"], 2.0)
        self.assertEqual(r["file_moyenne"], 0.2)   # (3 − 1) / (110 − 100)

    def test_jetons_emis(self):
        T = [{"fin_mur": T0 + 1, "generes": 10}, {"fin_mur": T0 + 2, "generes": 30}, {"fin_mur": T0 + 50, "generes": 99}]
        r = ap.jetons_emis(T, T0, T0 + 10)
        self.assertEqual(r, {"requetes": 2, "jetons": 40, "jetons_par_s": 4.0})

    def test_appels_regle_officielle(self):
        # un appel annulé sans premier jeton au-delà de 2 s compte comme dépassement, comme charge.analyse
        L = [{"type": "prevue", "numero": 1, "fenetre": 0, "prevu": 0.0},
             {"type": "tour", "conv": "c1", "numero": 1, "tour": 0, "prevu": 0.0, "fin": 1.0, "resultat": "ok", "appels": 2},
             {"type": "appel", "conv": "c1", "tour": 0, "rang": 0, "prevu": 0.0, "envoi": 0.0, "premier": 0.2, "fin": 1.0,
              "generes": 9, "statut": "ok", "tokens_entree": 100},
             {"type": "appel", "conv": "c1", "tour": 0, "rang": 1, "prevu": 0.0, "envoi": 0.0, "premier": None, "fin": 3.0,
              "generes": 0, "statut": "annule", "tokens_entree": 100}]
        p = self._f("journal.jsonl", "".join(json.dumps(x) + "\n" for x in L))
        r = ap.appels_et_tours(p)
        self.assertEqual(r["premier_jeton_s"]["au_dela_de_2_s"], 1)
        self.assertEqual(r["tour_p95_s"], 1.0)
        self.assertEqual(r["jetons_de_prompt_par_appel"], 100)

    def test_service_avant_l_essai(self):
        for n in ("cfg-20261122-032449", "cfg-20261122-050000", "cfg2-20261122-010000"):
            os.makedirs(os.path.join(self.d, "atelier", "services", n))
        debut = datetime.datetime(2026, 11, 22, 3, 29, tzinfo=datetime.timezone.utc).timestamp()
        self.assertTrue(ap.service_de(self.d, "cfg", debut).endswith("cfg-20261122-032449"))
        self.assertTrue(ap.service_de(self.d, "cfg").endswith("cfg-20261122-050000"))
        with self.assertRaises(FileNotFoundError):
            ap.service_de(self.d, "cfg", debut - 86400)

    def test_lire_jsonl_ligne_coupee(self):
        p = self._f("a.jsonl", json.dumps({"a": 1}) + "\n" + '{"a": 2' + "\n" + json.dumps({"b": 3}) + "\n")
        self.assertEqual(ap.lire_jsonl(p), [{"a": 1}, {"b": 3}])
        self.assertEqual(ap.lire_jsonl(p, filtre='"b"'), [{"b": 3}])


if __name__ == "__main__":
    unittest.main()
