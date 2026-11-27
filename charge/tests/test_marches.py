"""Séance des marches : arrêt anticipé d'une marche (charge.moteur.saturation) et calculs de charge.marches_outils.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_marches
"""
import json
import os
import tempfile
import unittest

from charge.marches_outils import calme, comparer_calmes, hote_selon_memoire, prefixe
from charge.moteur import saturation

INF = float("inf")


class TestSaturation(unittest.TestCase):
    def test_palier_tenu(self):
        self.assertIsNone(saturation([(i, 5.0) for i in range(100)], [], 0, 100, 120, 30))

    def test_tours_qui_tournent_encore_comptent_pour_leur_age(self):
        r = saturation([(i, 5.0) for i in range(100)], [90, 95, 96, 97, 98, 99], 0, 100, 140, 30)
        self.assertIn("> 30 s", r)

    def test_raccroches_infinis(self):
        self.assertIn("infini", saturation([(i, INF if i % 10 == 0 else 5) for i in range(100)], [], 0, 100, 120, 30))

    def test_derive_entre_les_deux_moities(self):
        r = saturation([(i, 5.0 if i < 50 else 9.0) for i in range(100)], [], 0, 100, 120, 30)
        self.assertIn("dérive", r)

    def test_petite_hausse_toleree(self):
        # 5 s puis 5,4 s : sous max(1,2 × 5, 5 + 0,5)
        self.assertIsNone(saturation([(i, 5.0 if i < 50 else 5.4) for i in range(100)], [], 0, 100, 120, 30))

    def test_file_plus_longue_que_le_lot(self):
        r = saturation([(i, 5.0) for i in range(100)], [], 0, 100, 120, 30, file_lot=[(40, 32)] * 10)
        self.assertIn("file d'attente 40.0 > lot 32.0", r)
        self.assertIsNone(saturation([(i, 5.0) for i in range(100)], [], 0, 100, 120, 30, file_lot=[(3, 30)] * 10))

    def test_hors_fenetre_ignore(self):
        self.assertIsNone(saturation([(-10, 100.0), (150, 100.0)] + [(i, 5.0) for i in range(100)], [], 0, 100, 120, 30))


class TestMarchesOutils(unittest.TestCase):
    def test_prefixe(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "prefixe.json")
            mesure = {"serveur": {"commun_entre_conversations": {"min": 5589, "median": 5600, "max": 5700},
                                  "tour_meme": {"en_plus_max": 3, "recalcules_moyen": 40},
                                  "tour_suivant": {"en_plus_max": 5, "recalcules_moyen": 900}}}
            json.dump(mesure, open(c, "w"))
            self.assertTrue(prefixe(c, 5568)["tenu"])
            self.assertFalse(prefixe(c, 6000)["tenu"])
            self.assertFalse(prefixe(os.path.join(d, "absent.json"), 5568)["tenu"])

    def test_asterisque_du_gabarit(self):
        ref = {"reussite": {"total": "2/3", "taux": 0.667}, "par_tache": {"a|S1": True, "b|S1": True, "c|S2": False}}
        gab = {"reussite": {"total": "2/3", "taux": 0.667}, "par_tache": {"a|S1": True, "b|S1": False, "c|S2": True}}
        r = comparer_calmes(ref, gab)
        self.assertEqual((r["taches_communes"], r["gagnees_par_le_gabarit"], r["perdues_par_le_gabarit"]), (3, 1, 1))
        self.assertEqual(r["ecart_points"], 0.0)
        self.assertIsNone(comparer_calmes({}, gab))

    def test_calme_garde_les_passages_distincts(self):
        # défaut relevé par Codex (16/11) : la clé (tâche, scénario) écrasait les 4 passages d'une tâche
        def calme_de(d, issues):
            os.makedirs(d)
            json.dump({"reussite": {"total": "x", "taux": 0.5, "par_scenario": {}}, "palier_zero": {"tenu": True, "tour_p95_s": 1}},
                      open(os.path.join(d, "rapport-calme.json"), "w"))
            with open(os.path.join(d, "journal.jsonl"), "w") as f:
                for i, (graine, ok) in enumerate(issues):
                    f.write(json.dumps({"type": "conversation", "numero": i, "conv": f"S1-a#{graine}", "tache": "S1-a",
                                        "scenario": "S1", "resultat": "finie", "reussie": ok}) + "\n")
            return calme(d)
        with tempfile.TemporaryDirectory() as d:
            ref = calme_de(os.path.join(d, "ref"), [(1, True), (2, True), (3, True), (4, False)])
            gab = calme_de(os.path.join(d, "gab"), [(1, True), (2, False), (3, True), (4, True)])
            self.assertEqual(len(ref["par_tache"]), 4)
            self.assertIn("S1-a#2|S1", ref["par_tache"])
            r = comparer_calmes(ref, gab)
            self.assertEqual((r["taches_communes"], r["gagnees_par_le_gabarit"], r["perdues_par_le_gabarit"]), (4, 1, 1))


class TestSeanceDApres(unittest.TestCase):
    def _capacite(self, d, essais):
        c = os.path.join(d, "c.json")
        json.dump({"essais": [{"fournisseur": f, "paliers": [{"debit_demande_s": r, "envoyes": n, "reussis": k}
                                                              for r, n, k in p]} for f, p in essais]}, open(c, "w"))
        return c

    def test_regle_des_robots(self):
        from charge.marches_outils import robots
        with tempfile.TemporaryDirectory() as d:
            # 274/min → 19,7 appels/s : openai tient 25/s → robot IA épinglé
            c = self._capacite(d, [("openai", [(9, 270, 270), (18, 810, 810), (25, 750, 748)])])
            self.assertEqual(robots(c, 274), "ia")
            # openai lâche à 25/s (3 % de 429) mais tient 18/s : bon pour 212/min (15,2/s), pas pour 274/min
            c = self._capacite(d, [("openai", [(9, 270, 270), (18, 810, 805), (25, 750, 720)]),
                                   ("openai,azure", [(9, 270, 270), (18, 810, 810), (25, 750, 750)])])
            self.assertEqual(robots(c, 212), "ia")
            self.assertEqual(robots(c, 274), "ia:openai,azure")
            c = self._capacite(d, [("openai", [(9, 270, 260)])])
            self.assertEqual(robots(c, 274), "scripte")
            self.assertEqual(robots(os.path.join(d, "absent.json"), 274), "ia")

    def test_acceptation_mtp(self):
        from charge.marches_outils import spec
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.prom"), os.path.join(d, "b.prom")
            open(a, "w").write('vllm:spec_decode_num_drafts_total{engine="0"} 100\nvllm:spec_decode_num_draft_tokens_total{engine="0"} 300\n'
                               'vllm:spec_decode_num_accepted_tokens_total{engine="0"} 150\n')
            open(b, "w").write('vllm:spec_decode_num_drafts_total{engine="0"} 1100\nvllm:spec_decode_num_draft_tokens_total{engine="0"} 3300\n'
                               'vllm:spec_decode_num_accepted_tokens_total{engine="0"} 1650\n'
                               'vllm:spec_decode_num_accepted_tokens_per_pos_total{engine="0",position="0"} 800\n'
                               'vllm:spec_decode_num_accepted_tokens_per_pos_created{engine="0",position="0"} 1794256290.2\n')
            r = spec(a, b)
            self.assertEqual((r["brouillons"], r["acceptation"], r["tokens_par_pas"]), (1000, 0.5, 2.5))
            self.assertEqual(r["acceptation_par_position"], {"0": 0.8})

    def test_accord_glouton(self):
        from charge.accord_glouton import comparer, premier_desaccord
        self.assertIsNone(premier_desaccord([1, 2, 3], [1, 2, 3]))
        self.assertEqual(premier_desaccord([1, 2, 3], [1, 5, 3]), 1)
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a"), os.path.join(d, "b")
            open(a, "w").write("\n".join(json.dumps({"i": i, "token_ids": [1, 2, 3, 4]}) for i in range(4)) + "\n")
            open(b, "w").write("\n".join(json.dumps({"i": i, "token_ids": [1, 2, 3, 4] if i < 2 else [1, 9, 9, 9]}) for i in range(4)) + "\n")
            r = comparer(a, b)
            self.assertEqual((r["appels"], r["identiques"], r["tokens_avant_desaccord"]), (4, 0.5, 0.625))


class TestTextes(unittest.TestCase):
    def test_texte_sans_systeme_ni_cle(self):
        from types import SimpleNamespace as N
        from charge.banc import Note
        from charge.moteur import ecrire_texte
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "t.jsonl")
            msgs = [{"role": "system", "content": "règlement secret"}, {"role": "assistant", "content": "Bonjour"},
                    {"role": "user", "content": "ma clé sk-or-v1-0123456789abcdef0123456789abcdef"}]
            ecrire_texte(c, N(numero=3, scenario="S1", tache="t", graine=7), N(id="t#7"), "finie", 1,
                         Note(True, 1, {"sans_interdit": False}), msgs)
            x = json.loads(open(c).read())
            self.assertEqual([m["role"] for m in x["messages"]], ["assistant", "user"])
            self.assertNotIn("sk-or", open(c).read())
            self.assertEqual((x["graves"], x["verdict"]), (1, {"sans_interdit": False}))


class TestRejeuInstrument(unittest.TestCase):
    def test_palier_rejete_pour_l_instrument_puis_rejoue(self):
        from charge.marches_outils import a_rejouer, fusionner
        def pal(d, valide, instrument):
            return {"debit_par_min": d, "valide": valide, "a_rejouer": instrument, "conditions": {"generateur": True}}
        with tempfile.TemporaryDirectory() as d:
            json.dump({"paliers": [pal(49.0, True, False), pal(60.0, False, True)]}, open(os.path.join(d, "rapport.json"), "w"))
            self.assertEqual(a_rejouer(d), [60.0])
            os.makedirs(os.path.join(d, "rejeu-60-1"))
            json.dump({"paliers": [pal(60.0, True, False)]}, open(os.path.join(d, "rejeu-60-1", "rapport.json"), "w"))
            self.assertIn("60/min : 2 tentatives, validé", fusionner(d))
            r = json.load(open(os.path.join(d, "rapport.json")))
            p = r["paliers"][1]
            self.assertEqual((p["valide"], p["source_journal"], len(p["tentatives"])), (True, "rejeu-60-1/journal.jsonl", 2))
            self.assertTrue(os.path.exists(os.path.join(d, "rapport-initial.json")))
            self.assertEqual(a_rejouer(d), [])
            # générateur saturé : aussi l'instrument
            json.dump({"paliers": [dict(pal(41.0, False, False), conditions={"generateur": False})]}, open(os.path.join(d, "rapport.json"), "w"))
            self.assertEqual(a_rejouer(d), [41.0])


class TestVerrouASec(unittest.TestCase):
    def test_une_seule_repetition_a_la_fois(self):
        import subprocess, time
        racine = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, VERROU_A_SEC=os.path.join(d, "v"))
            env.pop("A_SEC_VERROU", None)
            cmd = lambda nom, attente: ["bash", "-c", f"source pod/verrou-a-sec.sh; prendre_verrou_a_sec {nom}; sleep {attente}"]
            premier = subprocess.Popen(cmd("premier", 3), cwd=racine, env=env)
            time.sleep(1)
            r = subprocess.run(cmd("second", 0), cwd=racine, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 3)
            self.assertIn("RÉPÉTITION À SEC REFUSÉE", r.stderr)
            premier.wait()
            self.assertFalse(os.path.exists(env["VERROU_A_SEC"]))      # libéré à la sortie
            open(env["VERROU_A_SEC"], "w").write("999999 mort 10:00:00\n")
            r = subprocess.run(cmd("troisieme", 0), cwd=racine, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)                          # verrou abandonné : repris


class TestDecisions(unittest.TestCase):
    def test_d1(self):
        from charge.marches_outils import decider_drop
        ok = decider_drop({"acceptation": 0.80}, {"verdict": "comme la référence"}, 11800, 10200)
        self.assertTrue(ok["retenu"])
        self.assertFalse(decider_drop({"acceptation": 0.78}, {"verdict": "arrondis"}, 11800, 10200)["retenu"])        # < 78,5 %
        self.assertFalse(decider_drop({"acceptation": 0.81}, {"verdict": "à examiner"}, 11800, 10200)["retenu"])
        self.assertFalse(decider_drop({"acceptation": 0.81}, {"verdict": "arrondis"}, 10100, 10200)["retenu"])        # (3)
        self.assertFalse(decider_drop({"acceptation": 0.81}, {"verdict": "arrondis"}, None, 10200)["retenu"])

    def test_d2(self):
        from charge.marches_outils import decider_variante
        q = {"ecart_points": -1.5, "par_scenario_candidat": {"W3": 0.6}}
        self.assertTrue(decider_variante(12000, 10200, {"ecart_points": -2.0}, (0, 0), q)["retenue"])
        prov = decider_variante(12000, 10200, {"ecart_points": -2.0}, (0, 0), None)
        self.assertTrue(prov["retenue"] and prov["provisoire"])
        self.assertFalse(decider_variante(11000, 10200, {"ecart_points": 0.0}, (0, 0), q)["retenue"])      # ×1,08
        self.assertFalse(decider_variante(12000, 10200, {"ecart_points": -6.7}, (0, 0), q)["retenue"])
        self.assertFalse(decider_variante(12000, 10200, {"ecart_points": 0.0}, (0, 1), q)["retenue"])
        self.assertFalse(decider_variante(12000, 10200, {"ecart_points": 0.0}, (0, 0), {"ecart_points": -3.4})["retenue"])
        self.assertFalse(decider_variante(12000, 10200, {"ecart_points": 0.0}, (0, 0),
                                          {"ecart_points": 0.0, "par_scenario_candidat": {"W3": 0.45}})["retenue"])


class TestGrille(unittest.TestCase):
    def ecrire(self, d, sous, debit, valide, instrument=0, p95=5.0):
        os.makedirs(os.path.join(d, sous), exist_ok=True)
        json.dump({"paliers": [{"debit_par_min": debit, "valide": valide, "a_rejouer": instrument > 0, "instrument": instrument,
                                "clients": 10, "tours": {"p95_s": p95},
                                "conditions": {"tour_p95": p95 < 10, "generateur": True, "pannes": True}}]},
                  open(os.path.join(d, sous, "rapport.json"), "w"))

    def test_etat_et_fusion(self):
        from charge.marches_outils import fusion_grille, palier_etat
        with tempfile.TemporaryDirectory() as d:
            self.ecrire(d, "p154", 154.0, True, p95=6.0)
            self.ecrire(d, "p171", 171.0, False, instrument=1, p95=7.0)      # l'instrument seul
            self.ecrire(d, "p188", 188.0, False, p95=12.0)                    # le système
            self.ecrire(d, "p171-r1", 171.0, True, p95=7.5)
            self.assertEqual([palier_etat(os.path.join(d, x)) for x in ("p154", "p171", "p188")], ["valide", "instrument", "rejete"])
            open(os.path.join(d, "grille.txt"), "w").write("154 p154 valide\n171 p171 instrument\n188 p188 rejete\n171 p171-r1 valide\n")
            texte = fusion_grille(d)
            r = json.load(open(os.path.join(d, "rapport.json")))
            self.assertEqual([p["debit_par_min"] for p in r["paliers"]], [154.0, 171.0, 188.0])
            self.assertEqual((r["paliers"][1]["source_journal"], len(r["paliers"][1]["tentatives"])), ("p171-r1/journal.jsonl", 2))
            self.assertIn("154 valide → 171 instrument → 188 rejete → 171 valide", texte)


class TestHoteSelonMemoire(unittest.TestCase):
    """11/11 : l'offre de Vast annonçait 252 Go, le conteneur en avait 684 : l'hôte se choisit sur la mesure."""
    G = 1 << 30

    def test_684_gio_l_hote_de_la_finale(self):
        self.assertEqual(hote_selon_memoire(int(684.1 * self.G))["hote_gio"], 400)

    def test_252_gio_le_plan_b(self):
        r = hote_selon_memoire(int(251.9 * self.G))
        self.assertEqual((r["hote_gio"], r["memoire_min_gio"]), (150, 240))

    def test_bornes(self):
        self.assertEqual(hote_selon_memoire(500 * self.G)["hote_gio"], 400)
        self.assertEqual(hote_selon_memoire(240 * self.G)["hote_gio"], 150)
        self.assertEqual(hote_selon_memoire(200 * self.G)["hote_gio"], 0)


if __name__ == "__main__":
    unittest.main()
