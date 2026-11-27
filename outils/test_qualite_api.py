"""outils/qualite_api.py : le plan des passages (mêmes « tâche#graine » que les calmes des séances), le refus des
tâches de test, les passages imposés du moteur, le relevé du coût et le résumé par passage. Sans réseau.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest discover -s outils -p 'test_qualite_api.py'
"""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import qualite_api as q  # noqa: E402


class TestPlan(unittest.TestCase):
    def test_90_taches_par_passage(self):
        p = q.plan("2026", 2)
        self.assertEqual(len(p), 180)
        self.assertEqual(len({x["conv"] for x in p}), 180)
        par = {}
        for x in p:
            par.setdefault(x["tache"], []).append(x["passage"])
        self.assertEqual(len(par), 90)
        self.assertTrue(all(sorted(v) == [1, 2] for v in par.values()))

    def test_sous_ensemble_garde_les_memes_passages(self):
        complet = {x["conv"]: x for x in q.plan("2026", 4)}
        sous = q.plan("2026", 4, "S3,W3-montant-01")
        self.assertEqual(len(sous), 15 * 4 + 4)
        for x in sous:
            self.assertEqual(complet[x["conv"]], x)
        un = sous[0]["conv"]
        self.assertEqual([x["conv"] for x in q.plan("2026", 4, un)], [un])

    def test_tache_de_test_refusee(self):
        from mcp_banque.banque.taches import charger_gabarits
        test = charger_gabarits(split="test")[0]["id"]
        with self.assertRaises(SystemExit):
            q.plan("2026", 1, test)
        with self.assertRaises(SystemExit):
            q.plan("2026", 1, "inconnue-99")

    def test_passages_imposes_du_moteur(self):
        from charge import calendrier as cal
        t = cal.TiragesFixes([["S1", "S1-a", 5], ["W3", "W3-b", 7]])
        self.assertEqual(t.client_suivant(), (0, "S1", "S1-a", 5))
        self.assertEqual(t.client_suivant(), (1, "W3", "W3-b", 7))
        with self.assertRaises(RuntimeError):
            t.client_suivant()


class TestReleves(unittest.TestCase):
    def test_usage_du_flux(self):
        l = b'data: {"id":"x","provider":"DeepInfra","model":"m","choices":[],"usage":{"prompt_tokens":7000,' \
            b'"completion_tokens":40,"cost":0.0005,"prompt_tokens_details":{"cached_tokens":6000}}}'
        u = q._releve_usage(l)
        self.assertEqual((u["fournisseur"], u["prompt"], u["cache"], u["completion"], u["cout_usd"]),
                         ("DeepInfra", 7000, 6000, 40, 0.0005))
        self.assertIsNone(q._releve_usage(b'data: {"choices":[{"delta":{"content":"usage"}}]}'))
        self.assertIsNone(q._releve_usage(b"data: [DONE]"))

    def test_resume_par_passage(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            passages = [{"scenario": "S1", "tache": "S1-a", "graine": g, "passage": i + 1, "conv": f"S1-a#{g}"}
                        for i, g in enumerate((11, 22))]
            (d / "plan.json").write_text(json.dumps({"config": {"agent": "x"}, "passages": passages}))
            with open(d / "journal.jsonl", "w") as f:
                for x, ok in zip(passages, (True, False)):
                    f.write(json.dumps({"type": "conversation", "conv": x["conv"], "tache": "S1-a", "scenario": "S1",
                                        "resultat": "finie", "reussie": ok, "graves": 0}) + "\n")
            (d / "textes.jsonl").write_text(json.dumps({"conv": "S1-a#22", "verdict": {"etat_final": True,
                                                        "actions_obligatoires": False, "informations_dues": True,
                                                        "sans_interdit": True, "plafond_depasse": False}}) + "\n")
            (d / "couts-agent.jsonl").write_text(json.dumps({"statut": 200, "cout_usd": 0.001, "fournisseur": "F"}) + "\n")
            (d / "rapport-calme.json").write_text(json.dumps({"robots_ia": {"cout_total_usd": 0.0008}}))
            ref = d / "ref.jsonl"
            ref.write_text("".join(json.dumps({"type": "conversation", "conv": c, "resultat": "finie", "reussie": True}) + "\n"
                                   for c in ("S1-a#11", "S1-a#22")))
            r = q.resumer(d, str(ref))
            self.assertEqual(r["reussite"]["total"], "1/2")
            self.assertEqual(r["par_tache"]["S1-a"]["passages"], {"1": {"conv": "S1-a#11", "reussie": True},
                                                                  "2": {"conv": "S1-a#22", "reussie": False}})
            self.assertEqual(r["perdus"][0]["manque"], ["actions_obligatoires"])
            self.assertEqual(r["cout"]["total_usd"], 0.0018)
            self.assertEqual(r["comparaison"]["perdus"], ["S1-a#22"])
            self.assertEqual(r["comparaison"]["ecart_points"], -50.0)


if __name__ == "__main__":
    unittest.main()
