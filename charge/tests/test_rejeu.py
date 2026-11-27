"""Le rejeu sans robots (banc/plan-optimisation.md § 1.2 et § 1.4), à sec contre le faux agent : le sel, l'ordre des
appels, `min_tokens` et `ignore_eos` transmis, la priorité, l'absence de cache au-delà du préfixe entre deux clients de
la même conversation, et l'analyse des paliers robots sur le même journal.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_rejeu
"""
import asyncio
import collections
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

from charge import analyse, rejeu as rj
from charge.moteur import Config, Seance

PREFIXE = 40


def enregistrement(chemin, n=12, graine=3, marque=0):
    """n conversations, 3 tâches de 2 scénarios ; tour 0 : 2 appels, tour 1 : 1 appel ; chaque appel prolonge le
    précédent (prompt + sortie + résultat d'outil), après un préfixe commun de PREFIXE tokens."""
    r = random.Random(graine)
    with open(chemin, "w") as f:
        f.write(json.dumps({"type": "entete", "gabarit_sha256": "0" * 64, "partie": "dev"}) + "\n")
        for c in range(n):
            tache = ["S1-a-01", "S1-a-02", "W1-b-01"][c % 3]
            conv = f"{tache}#{1000 + c}"
            prompt = list(range(1, PREFIXE + 1)) + [marque or r.randrange(5000, 9000)] + [r.randrange(5000, 9000) for _ in range(19)]
            k = 0
            for tour, rangs in ((0, 2), (1, 1)):
                if tour:
                    prompt = prompt + [r.randrange(5000, 9000) for _ in range(8)]   # le message du client
                for rang in range(rangs):
                    sortie = [r.randrange(5000, 9000) for _ in range(5 + rang)]
                    f.write(json.dumps({"type": "appel", "conv": conv, "appel": k, "tour": tour, "rang": rang, "scenario": tache[:2],
                                        "prompt_token_ids": prompt, "token_ids": sortie, "fin_raison": "stop"}) + "\n")
                    prompt = prompt + sortie + [r.randrange(5000, 9000) for _ in range(6)]
                    k += 1
    return chemin


def port_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class TestReservoir(unittest.TestCase):
    def test_prefixe_tours_et_choix(self):
        with tempfile.TemporaryDirectory() as d:
            R = rj.Reservoir(enregistrement(os.path.join(d, "e.jsonl")))
            self.assertEqual(R.prefixe, PREFIXE)
            self.assertEqual(R.taches_par_scenario(), {"S1": ["S1-a-01", "S1-a-02"], "W1": ["W1-b-01"]})
            v = R.convs["S1-a-01#1000"]
            self.assertEqual([len(t) for t in v["tours"]], [2, 1])
            vus = [R.choisir("S1-a-01", "S1") for _ in range(5)]
            self.assertEqual(vus[:4], sorted(R.par_tache["S1-a-01"]) * 1)    # tour à tour parmi les 4 de la tâche
            self.assertEqual(vus[4], vus[0])
            self.assertIn(R.choisir("inconnue", "W1"), R.par_scenario["W1"])   # à défaut, le scénario

    def test_sel(self):
        ch = list(range(200, 210))
        self.assertEqual(rj.sel(4207, ch), [207, 200, 202, 204, 200, 200, 200])   # 0004207, les unités d'abord
        self.assertEqual(rj.sel(4207, ch, 9_999_000), [207, 200, 202, 203, 200, 200, 200])   # (9 999 000 + 4 207) mod 10⁷
        self.assertTrue(all(rj.sel(n, ch, 123)[0] != rj.sel(n + 1, ch, 123)[0] for n in range(50)))   # voisins : 1er token
        self.assertNotEqual(rj.sel(1, ch), rj.sel(2, ch))

    def test_melange_reproductible_et_dans_la_part(self):
        tirs = [rj.du_melange(g, 0.2) for g in range(5000)]
        self.assertAlmostEqual(sum(tirs) / 5000, 0.2, delta=0.02)
        self.assertEqual(tirs, [rj.du_melange(g, 0.2) for g in range(5000)])
        self.assertFalse(any(rj.du_melange(g, 0.0) for g in range(500)))
        p = list(range(10))
        self.assertEqual(rj.saler(p, 4, [99, 98]), [0, 1, 2, 3, 99, 98, 4, 5, 6, 7, 8, 9])

    def test_corps_et_echeance(self):
        c = rj.corps_appel("m", [1, 2], 7, rj.echeance_ms(12.3456))
        self.assertEqual((c["max_tokens"], c["min_tokens"], c["ignore_eos"], c["temperature"], c["priority"]), (7, 7, True, 0.0, 22346))
        self.assertNotIn("priority", rj.corps_appel("m", [1], 3))


class TestRejeuContreLeFauxAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.port = port_libre()
        cls.requetes = os.path.join(cls.d, "requetes.jsonl")
        cls.serveur = subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(cls.port), "--vitesse", "20",
                                        "--max-seqs", "64", "--politique", "priority", "--journal-requetes", cls.requetes],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/health", timeout=1)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = enregistrement(os.path.join(cls.d, "e.jsonl"))
        autre = enregistrement(os.path.join(cls.d, "autre.jsonl"), graine=7, marque=4999)   # le « hors scénario »
        base = dict(rejeu=e, priorite=True, paliers=[40.0], chauffe_min_s=4, chauffe_max_s=4, fenetre_s=15, vidage_max_s=60,
                    facteur_reflexion=0.05, url=f"http://127.0.0.1:{cls.port}", modele="faux", traces="non", carte="simulee",
                    delai_outil_s=0.05)
        cls.journal = asyncio.run(Seance(Config(**base, sortie=os.path.join(cls.d, "seance"))).lancer())
        cls.L = [json.loads(l) for l in open(cls.journal)]
        cls.R = rj.Reservoir(e)
        cls.Q = [json.loads(l) for l in open(cls.requetes)]
        # un second passage sur le même serveur (le palier suivant d'une marche), avec le mélange à 50 %
        n_avant = len(cls.Q)
        cls.journal2 = asyncio.run(Seance(Config(**base, sortie=os.path.join(cls.d, "seance2"), rejeu_autre=autre,
                                                 rejeu_part=0.5)).lancer())
        cls.L2 = [json.loads(l) for l in open(cls.journal2)]
        cls.Q2 = [json.loads(l) for l in open(cls.requetes)][n_avant:]
        cls.R2 = rj.Reservoir(autre)

    @classmethod
    def tearDownClass(cls):
        cls.serveur.terminate()
        cls.serveur.wait(10)

    def test_le_sel_juste_apres_le_prefixe(self):
        sel_par_client = collections.defaultdict(set)
        tete = next(l for l in self.L if l["type"] == "seance")
        chiffres = tete["robot"]["sel_chiffres"]
        self.assertEqual(chiffres, [100 + ord(c) for c in "0123456789"])     # lus par /tokenize, un token chacun
        for q in self.Q:
            p = q["prompt"]
            self.assertEqual(p[:PREFIXE], list(range(1, PREFIXE + 1)))
            self.assertTrue(all(t in chiffres for t in p[PREFIXE:PREFIXE + 7]))
            sel_par_client[tuple(p[PREFIXE:PREFIXE + 7])].add(tuple(p[PREFIXE + 7:PREFIXE + 27]))
        self.assertGreater(len(sel_par_client), 5)

    def test_min_tokens_ignore_eos_et_priorite_transmis(self):
        longueurs = {len(a["token_ids"]) for v in self.R.convs.values() for t in v["tours"] for a in t}
        for q in self.Q:
            self.assertEqual(q["max_tokens"], q["min_tokens"])
            self.assertIn(q["max_tokens"], longueurs)
            self.assertIs(q["ignore_eos"], True)
            self.assertEqual(q["temperature"], 0.0)
            self.assertIsInstance(q["priority"], int)
        tours = {(l["conv"], l["tour"]): l["prevu"] for l in self.L if l["type"] == "tour"}
        appels = [l for l in self.L if l["type"] == "appel" and l["statut"] == "ok"]
        self.assertTrue(appels)

    def test_l_ordre_des_appels(self):
        """Chaque conversation rejouée envoie ses appels dans l'ordre enregistré : tour par tour, rang par rang, et
        chaque prompt (sel retiré) est celui de l'enregistrement."""
        par_conv = collections.defaultdict(list)
        for l in self.L:
            if l["type"] == "appel":
                par_conv[l["conv"]].append((l["envoi"], l["tour"], l["rang"]))
        for c, v in par_conv.items():
            v.sort()
            self.assertEqual([(t, r) for _, t, r in v], sorted((t, r) for _, t, r in v), c)
        enreg = {tuple(a["prompt_token_ids"]) for v in self.R.convs.values() for t in v["tours"] for a in t}
        for q in self.Q:
            p = q["prompt"]
            self.assertIn(tuple(p[:PREFIXE] + p[PREFIXE + 7:]), enreg)

    def test_pas_de_cache_au_dela_du_prefixe_entre_clients(self):
        conv_de = {}
        for l in self.L:
            if l["type"] == "conversation":
                conv_de[l["conv"]] = l["source"]
        premiers = [l for l in self.L if l["type"] == "appel" and l["tour"] == 0 and l["rang"] == 0 and l["statut"] == "ok"]
        meme_source = collections.Counter(conv_de[a["conv"]] for a in premiers)
        self.assertTrue(any(n >= 2 for n in meme_source.values()))       # des clients rejouent la même conversation
        for a in premiers:
            self.assertLessEqual(a["tokens_cache"], PREFIXE // 16 * 16)   # le préfixe commun, rien au-delà
        suivants = [l for l in self.L if l["type"] == "appel" and l["rang"] == 1 and l["statut"] == "ok"]
        self.assertTrue(any(a["tokens_cache"] > PREFIXE for a in suivants))   # le cache de sa propre conversation sert

    def test_la_meme_analyse(self):
        p = analyse.analyser(self.journal)["paliers"][0]
        self.assertGreater(p["clients"], 3)
        self.assertTrue(p["conditions"]["cache_au_dela"])
        self.assertTrue(p["conditions"]["robots_a_l_heure"])
        self.assertTrue(p["generateur"]["robots_a_l_heure"]["sans_objet_rejeu"])
        self.assertEqual(p["finies"], p["clients"])
        self.assertEqual(p["appels_par_tour"], {1: p["appels_par_tour"].get(1, 0), 2: p["appels_par_tour"][2]})


class TestSecondPassageEtMelange(TestRejeuContreLeFauxAgent):
    """Le second passage sur le même serveur : jamais le cache du premier au-delà du préfixe (les sels diffèrent) ; et
    le mélange : environ la moitié des clients tirés du second réservoir, avec ses propres prompts."""
    test_le_sel_juste_apres_le_prefixe = test_min_tokens_ignore_eos_et_priorite_transmis = None
    test_l_ordre_des_appels = test_pas_de_cache_au_dela_du_prefixe_entre_clients = test_la_meme_analyse = None

    def test_pas_de_cache_du_passage_precedent(self):
        t1 = next(l for l in self.L if l["type"] == "seance")["robot"]["sel_base"]
        t2 = next(l for l in self.L2 if l["type"] == "seance")["robot"]["sel_base"]
        self.assertNotEqual(t1, t2)
        premiers = [l for l in self.L2 if l["type"] == "appel" and l["tour"] == 0 and l["rang"] == 0 and l["statut"] == "ok"]
        self.assertTrue(premiers)
        self.assertTrue(all(a["tokens_cache"] <= PREFIXE // 16 * 16 for a in premiers), [a["tokens_cache"] for a in premiers])
        self.assertTrue(analyse.analyser(self.journal2)["paliers"][0]["conditions"]["cache_au_dela"])

    def test_le_melange(self):
        convs = [l for l in self.L2 if l["type"] == "conversation"]
        par = collections.Counter(l["reservoir"] for l in convs)
        self.assertGreater(par["autre"], 0)
        self.assertGreater(par["principal"], 0)
        tete = next(l for l in self.L2 if l["type"] == "seance")
        self.assertEqual(tete["robot"]["melange"]["part"], 0.5)
        autres = {tuple(a["prompt_token_ids"]) for v in self.R2.convs.values() for t in v["tours"] for a in t}
        for q in self.Q2:
            p = tuple(q["prompt"][:PREFIXE] + q["prompt"][PREFIXE + 7:])
            if p[PREFIXE] == 4999:     # la marque des prompts du second réservoir
                self.assertIn(p, autres)


if __name__ == "__main__":
    unittest.main()
