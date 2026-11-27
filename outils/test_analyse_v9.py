"""Tests de outils/analyse_v9.py sur des données fabriquées. Bibliothèque standard seulement.

Lancer : python3 -m unittest outils/test_analyse_v9.py -v
"""
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import analyse_v9 as a  # noqa: E402

PROM0 = """# HELP x
vllm:iteration_tokens_total_bucket{engine="0",le="64.0",model_name="m"} 10
vllm:iteration_tokens_total_bucket{engine="0",le="512.0",model_name="m"} 20
vllm:iteration_tokens_total_bucket{engine="0",le="+Inf",model_name="m"} 20
vllm:iteration_tokens_total_sum{engine="0",model_name="m"} 2000
vllm:iteration_tokens_total_count{engine="0",model_name="m"} 20
vllm:prompt_tokens_by_source_total{engine="0",model_name="m",source="local_compute"} 5
"""
PROM1 = """vllm:iteration_tokens_total_bucket{engine="0",le="64.0",model_name="m"} 60
vllm:iteration_tokens_total_bucket{engine="0",le="512.0",model_name="m"} 110
vllm:iteration_tokens_total_bucket{engine="0",le="+Inf",model_name="m"} 120
vllm:iteration_tokens_total_sum{engine="0",model_name="m"} 22000
vllm:iteration_tokens_total_count{engine="0",model_name="m"} 120
vllm:prompt_tokens_by_source_total{engine="0",model_name="m",source="local_compute"} 15
"""


def ecrire(chemin, texte):
    with open(chemin, "w") as f:
        f.write(texte)


class Prometheus(unittest.TestCase):
    def test_lecture_et_difference(self):
        p0, p1 = a.lire_prom(PROM0), a.lire_prom(PROM1)
        h = a.delta_histo(a.histo(p0, "vllm:iteration_tokens_total"), a.histo(p1, "vllm:iteration_tokens_total"))
        self.assertEqual(h["compte"], 100)
        self.assertEqual(h["somme"], 20000)
        self.assertEqual(h["par_seau"], [50, 40, 10])
        self.assertEqual(a.compteur(p0, p1, "vllm:prompt_tokens_by_source_total", source="local_compute"), 10)

    def test_quantile_interpole_dans_le_seau(self):
        h = {"bornes": [1.0, 2.0, float("inf")], "cumuls": [50, 100, 100], "compte": 100, "somme": 0}
        self.assertAlmostEqual(a.quantile_histo(h, 0.5), 1.0)
        self.assertAlmostEqual(a.quantile_histo(h, 0.75), 1.5)
        self.assertAlmostEqual(a.quantile_histo(h, 0.25), 0.5)


class Droite(unittest.TestCase):
    def test_droite_exacte(self):
        xs = [128, 137, 148, 159]
        ys = [12.9 + 0.044 * x for x in xs]
        d = a.droite(xs, ys)
        self.assertAlmostEqual(d["fixe"], 12.9, places=6)
        self.assertAlmostEqual(d["variable"], 0.044, places=8)
        self.assertAlmostEqual(d["r2"], 1.0, places=9)

    def test_union_des_intervalles(self):
        self.assertAlmostEqual(a.union([(0, 1), (0.5, 2), (3, 4)]), 3.0)
        self.assertEqual(a.union([]), 0.0)


class Journal(unittest.TestCase):
    def test_couts_par_phase(self):
        b = {"chauffe": 0.0, "f0": 10.0, "f1": 20.0, "fin_vidage": 30.0, "fin": 30.0}
        robots = [{"fin": 5, "cout_usd": 1.0}, {"fin": 15, "cout_usd": 2.0}, {"fin": 25, "cout_usd": 1.0},
                  {"fin": 26, "cout_usd": None}]
        c = a.couts_robots(robots, b)
        self.assertEqual(c["total_usd"], 4.0)
        self.assertEqual(c["fenetre"]["usd"], 2.0)
        self.assertEqual(c["apres_fenetre"]["appels"], 2)
        self.assertEqual(c["sans_cout"], 1)
        self.assertAlmostEqual(c["part_hors_fenetre"], 0.5)

    def test_decomposition_du_tour(self):
        j = {"appel": [{"conv": "c", "tour": 1, "envoi": 11.0, "premier": 11.2, "fin": 12.0},
                       {"conv": "c", "tour": 1, "envoi": 12.3, "premier": 12.4, "fin": 13.0}],
             "outil": [{"conv": "c", "tour": 1, "debut": 12.0, "fin": 12.3}, {"conv": "c", "tour": 1, "debut": 12.0, "fin": 12.2}],
             "tour": [{"conv": "c", "tour": 1, "prevu": 11.0, "duree": 2.0, "retard_envoi": 0.0, "resultat": "ok"}]}
        d = a.decomposer_tours(j, {"f0": 10.0, "f1": 20.0})
        self.assertEqual(d["n"], 1)
        self.assertAlmostEqual(d["moyen"]["premier_token"], 0.3)
        self.assertAlmostEqual(d["moyen"]["generation"], 1.4)
        self.assertAlmostEqual(d["moyen"]["outils"], 0.3)
        self.assertAlmostEqual(d["moyen"]["reste"], 0.0)

    def test_appels_isoles(self):
        # Le premier appel est seul en vol ; les deux suivants se chevauchent.
        ap = [{"envoi": 0.0, "premier": 0.1, "fin": 1.1, "generes": 33},
              {"envoi": 2.0, "premier": 2.1, "fin": 3.0, "generes": 33},
              {"envoi": 2.5, "premier": 2.6, "fin": 3.5, "generes": 33}]
        r = a.appels_isoles(ap, L=3.2)
        self.assertEqual(r["n"], 1)
        self.assertAlmostEqual(r["moyenne"], 1000 * 1.0 / (32 / 3.2))
        self.assertEqual(r["selon_autres"]["1"]["n"], 2)


class LogVllm(unittest.TestCase):
    def test_lignes_periodiques_et_periode(self):
        texte = (
            "(APIServer pid=1) INFO 11-17 10:00:05 [loggers.py:335] Engine 000: Avg prompt throughput: 2400.0 tokens/s, "
            "Avg generation throughput: 1000.0 tokens/s, Running: 12 reqs, Waiting: 0 reqs, GPU KV cache usage: 30.0%, "
            "Prefix cache hit rate: 93.0%, External prefix cache hit rate: 0.0%\n"
            "(APIServer pid=1) INFO 11-17 10:00:05 [metrics.py:120] SpecDecoding metrics: Mean acceptance length: 3.20, "
            "Accepted throughput: 690.00 tokens/s, Drafted throughput: 945.00 tokens/s, Accepted: 6900 tokens\n"
            "(EngineCore pid=2) WARNING 11-17 09:00:00 [jit_monitor.py:140] Triton kernel JIT compilation during inference: x\n"
            "[rank0]:[W1117 08:42:06.5 CUDACachingAllocator.cpp:3933] memory allocation failed with OOM on device 0\n")
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "vllm.log")
            ecrire(c, texte)
            lg = a.lire_vllm_log(c, 2026)
        self.assertEqual(len(lg["stats"]), 1)
        self.assertEqual(lg["oom_au_chargement"], 1)
        self.assertEqual(len(lg["avertissements"]), 1)
        t = lg["stats"][0][0]
        f = a.vllm_fenetre(lg, t - 1, t + 1)
        # 945/3 = 315 brouillons/s ; L = 1 + 690/315 ; T = L × 12 / 1000 tokens/s.
        L = 1 + 690 / 315
        self.assertAlmostEqual(f["tokens_par_pas_requete"], L)
        self.assertAlmostEqual(f["periode_pas_ms"], 1000 * L * 12 / 1000)


class SeanceFabriquee(unittest.TestCase):
    def test_bout_en_bout(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p100")
            os.makedirs(p)
            ecrire(os.path.join(d, "grille.txt"), "100 p100 valide\n")
            ecrire(os.path.join(p, "metrics-fenetre-0-debut.prom"), PROM0)
            ecrire(os.path.join(p, "metrics-fenetre-0-fin.prom"), PROM1)
            lignes = [{"type": "seance", "debut_mur": 1.0e9},
                      {"type": "palier", "evenement": "chauffe", "t": 0.0},
                      {"type": "palier", "evenement": "fenetre", "t": 10.0},
                      {"type": "palier", "evenement": "fin_fenetre", "t": 20.0},
                      {"type": "palier", "evenement": "fin_vidage", "t": 25.0},
                      {"type": "appel", "conv": "c", "tour": 0, "envoi": 11.0, "premier": 11.3, "fin": 12.0,
                       "generes": 20, "tokens_entree": 100, "tokens_cache": 90, "statut": "ok"},
                      {"type": "tour", "conv": "c", "tour": 0, "prevu": 11.0, "duree": 1.0, "retard_envoi": 0.0,
                       "resultat": "ok"},
                      {"type": "robot", "conv": "c", "tour": 0, "debut": 9.0, "fin": 10.5, "cout_usd": 0.001},
                      {"type": "conversation", "conv": "c", "fenetre": 0, "reussie": True, "resultat": "finie", "fin": 13},
                      {"type": "fin", "t": 25.0}]
            ecrire(os.path.join(p, "journal.jsonl"), "\n".join(json.dumps(x) for x in lignes) + "\n")
            r = a.analyser_seance("X", d)
        q = r["paliers"]["p100"]["pas"]
        self.assertEqual(q["pas"], 100)
        self.assertAlmostEqual(q["tokens_par_pas"], 200.0)
        self.assertAlmostEqual(q["duree_pas_cumulee_ms"], 100.0)   # 10 s pour 100 pas
        self.assertAlmostEqual(q["part_pas_au_dela_512"], 0.1)
        self.assertEqual(r["paliers"]["p100"]["conversations_fenetre"]["reussies"], 1)
        self.assertAlmostEqual(r["paliers"]["p100"]["robots"]["fenetre"]["usd"], 0.001)


if __name__ == "__main__":
    unittest.main()
