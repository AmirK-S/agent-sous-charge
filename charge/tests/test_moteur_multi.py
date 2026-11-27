"""Le générateur en plusieurs processus (charge/moteur_multi.py) contre un seul (charge/moteur.py), en rejeu sur le faux
serveur : même calendrier (numéros, scénarios, tâches, graines, instants prévus relatifs), mêmes conversations rejouées
(même source, même réservoir, mélange compris), partage déterministe numéro mod N, un seul journal au format habituel
que charge.analyse lit (les journaux des travailleurs gardés), sur deux paliers (frontières des fenêtres et changement
de palier compris) ; un travailleur tué invalide le palier ; la fusion saute une ligne tronquée sans rien perdre d'autre."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

from charge.analyse import analyser
from charge.moteur import Config, Seance
from charge.moteur_multi import Pilote
from charge.tests.test_rejeu import enregistrement, port_libre


class TestMoteurMulti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.port = port_libre()
        cls.serveur = subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(cls.port), "--vitesse", "20",
                                        "--max-seqs", "64"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/health", timeout=1)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = enregistrement(os.path.join(cls.d, "e.jsonl"))
        autre = enregistrement(os.path.join(cls.d, "autre.jsonl"), graine=7, marque=4999)
        base = dict(rejeu=e, rejeu_autre=autre, rejeu_part=0.5, paliers=[60.0, 90.0], chauffe_min_s=4, chauffe_max_s=4, fenetre_s=10,
                    vidage_max_s=60, facteur_reflexion=0.05, url=f"http://127.0.0.1:{cls.port}", modele="faux", traces="non",
                    carte="simulee", delai_outil_s=0.05, graine="4242", sel_base=1234567, sel_chiffres="15,16,17,18,19,20,21,22,23,24",
                    gel_gc=True)
        cls.j1 = asyncio.run(Seance(Config(**base, sortie=os.path.join(cls.d, "un"))).lancer())
        cls.jn = asyncio.run(Pilote(Config(**base, sortie=os.path.join(cls.d, "trois")), n=3).lancer())
        cls.L1 = [json.loads(l) for l in open(cls.j1)]
        cls.Ln = [json.loads(l) for l in open(cls.jn)]

    @classmethod
    def tearDownClass(cls):
        cls.serveur.terminate()
        cls.serveur.wait(10)

    def prevues(self, L):
        return {l["numero"]: l for l in L if l["type"] == "prevue"}

    def bornes(self, L):
        return {(l["palier"], l["evenement"]): l["t"] for l in L if l["type"] == "palier" and l["evenement"] != "invalide"}

    def test_meme_calendrier_complet(self):
        # les bornes des paliers (chauffe, fenêtre, fin de fenêtre, deux paliers) : mêmes instants relatifs
        b1, bn = self.bornes(self.L1), self.bornes(self.Ln)
        self.assertEqual(set(b1), set(bn))
        self.assertIn((1, "fin_fenetre"), b1)
        t1, tn = b1[(0, "chauffe")], bn[(0, "chauffe")]
        for k in b1:
            if k[1] != "fin_vidage":   # le vidage dure jusqu'à la dernière conversation de la fenêtre : pas un instant du calendrier
                self.assertAlmostEqual(b1[k] - t1, bn[k] - tn, delta=0.1, msg=str(k))
        # TOUTES les arrivées prévues jusqu'à la fin de la dernière fenêtre : mêmes clients, même palier, mêmes instants
        f1 = min(b1[(1, "fin_fenetre")] - t1, bn[(1, "fin_fenetre")] - tn) - 0.2
        a = [l for l in self.L1 if l["type"] == "prevue" and l["prevu"] - t1 < f1]
        b = [l for l in self.Ln if l["type"] == "prevue" and l["prevu"] - tn < f1]
        self.assertGreater(len(a), 20)
        self.assertEqual([(l["numero"], l["scenario"], l["tache"], l["graine"], l["palier"]) for l in a],
                         [(l["numero"], l["scenario"], l["tache"], l["graine"], l["palier"]) for l in b])
        self.assertEqual({l["palier"] for l in a}, {0, 1})                   # le changement de palier est dedans
        for x, y in zip(a, b):
            self.assertAlmostEqual(x["prevu"] - t1, y["prevu"] - tn, delta=0.1)
            self.assertEqual(y["travailleur"], y["numero"] % 3)
        # l'appartenance aux fenêtres : la même, sauf une arrivée à moins de 0,1 s d'une borne (la borne bouge de quelques ms)
        bords = [v - t1 for k, v in b1.items() if k[1] in ("fenetre", "fin_fenetre")]
        diff = [x["numero"] for x, y in zip(a, b) if x["fenetre"] != y["fenetre"]
                and not any(abs(x["prevu"] - t1 - u) < 0.1 for u in bords)]
        self.assertEqual(diff, [])

    def test_memes_conversations(self):
        c1 = {l["numero"]: (l["source"], l["reservoir"]) for l in self.L1 if l["type"] == "conversation"}
        cn = {l["numero"]: (l["source"], l["reservoir"]) for l in self.Ln if l["type"] == "conversation"}
        communs = sorted(set(c1) & set(cn))
        self.assertGreater(len(communs), 10)
        self.assertEqual({k: c1[k] for k in communs}, {k: cn[k] for k in communs})
        self.assertEqual({r for _, r in cn.values()}, {"principal", "autre"})

    def test_un_journal_au_format_habituel(self):
        self.assertEqual(self.Ln[0]["type"], "seance")
        self.assertEqual(self.Ln[-1]["type"], "fin")
        g = self.Ln[0]["robot"]["generateur"]
        self.assertEqual(g["travailleurs"], 3)
        self.assertEqual(len(g["pids"]), 3)
        d = os.path.dirname(self.jn)
        # les sources de la fusion sont gardées
        self.assertTrue(os.path.exists(os.path.join(d, "journal-pilote.jsonl")))
        self.assertTrue(all(os.path.exists(os.path.join(d, f"travailleur-{k}", "journal.jsonl")) for k in range(3)))
        # chaque arrivée prévue a été reçue par son travailleur : le débit offert se réconcilie
        recues = {l["numero"] for l in self.Ln if l["type"] == "recue"}
        self.assertEqual(recues, {l["numero"] for l in self.Ln if l["type"] == "prevue"})
        self.assertFalse(any(l["type"] == "palier" and l["evenement"] == "invalide" for l in self.Ln))
        p1, pn = analyser(self.j1)["paliers"][0], analyser(self.jn)["paliers"][0]
        self.assertEqual(p1["clients"], pn["clients"])
        self.assertEqual(pn["pannes"]["nombre"], 0)
        self.assertGreater(pn["tours"]["nombre"], 0)
        cpu = [l for l in self.Ln if l["type"] == "sonde" and l.get("src") == "cpu"]
        self.assertTrue(any("cpu_travailleur_2" in l for l in cpu))
        self.assertEqual(sum(1 for l in self.Ln if l["type"] == "gc_gele"), 4)   # le pilote et les trois travailleurs

    def test_pas_de_fausses_orphelines(self):
        # l'état des travailleurs est redemandé après chaque lecture de /metrics : pas d'excès dû au retard de l'état réuni
        vol = [l for l in self.Ln if l["type"] == "sonde" and l.get("src") == "vol"]
        self.assertTrue(vol and all(l["etat_frais"] for l in vol[2:-3]))
        self.assertLess(max(l["exces_consecutifs"] for l in vol), 2)
        self.assertTrue(analyser(self.jn)["paliers"][0]["conditions"]["orphelines"])



class TestGardes(unittest.TestCase):
    """Les gardes de temps des travailleurs : un robot qui ne répond jamais donne ErreurRobot (une panne de l'instrument,
    comptée), un appel du banc qui pend donne ErreurGarde (une erreur d'outil, comptée), à l'heure."""

    def test_robot_muet(self):
        from charge.moteur_multi import RobotBorne
        from charge.robots import ErreurRobot

        class Muet:
            async def premier_message(self):
                await asyncio.sleep(3600)

        async def jouer():
            t = time.monotonic()
            with self.assertRaises(ErreurRobot):
                await RobotBorne(Muet(), 0.2).premier_message()
            return time.monotonic() - t
        self.assertLess(asyncio.run(jouer()), 1.0)

    def test_banc_qui_pend(self):
        from charge.moteur_multi import ErreurGarde, borner_banc

        class Banc:
            async def ouvrir(self, tache, graine):
                await asyncio.sleep(3600)

            async def fermer(self, conv):
                return "note"

        b = Banc()
        borner_banc(b, 0.2)

        async def jouer():
            with self.assertRaises(ErreurGarde):
                await b.ouvrir("t", 1)
            return await b.fermer("c")
        self.assertEqual(asyncio.run(jouer()), "note")


class TestTravailleurMort(unittest.TestCase):
    """Un travailleur tué en plein palier : le pilote le voit, invalide le palier (charge.analyse : panne de
    l'instrument), finit, et fusionne ce qui reste ; les arrivées perdues manquent à la réconciliation."""

    def test_palier_invalide(self):
        import signal
        import threading
        d = tempfile.mkdtemp()
        port = port_libre()
        serveur = subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(port), "--vitesse", "20", "--max-seqs", "64"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1)
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(0.1)
            e = enregistrement(os.path.join(d, "e.jsonl"))
            cfg = Config(rejeu=e, paliers=[90.0], chauffe_min_s=3, chauffe_max_s=3, fenetre_s=8, vidage_max_s=10, facteur_reflexion=0.05,
                         url=f"http://127.0.0.1:{port}", modele="faux", traces="non", carte="simulee", delai_outil_s=0.05,
                         graine="4242", sel_base=1234567, sel_chiffres="15,16,17,18,19,20,21,22,23,24", sortie=os.path.join(d, "s"))
            pilote = Pilote(cfg, n=2)

            def tuer():
                for _ in range(600):
                    if pilote.pids:
                        break
                    time.sleep(0.05)
                time.sleep(4)
                os.kill(pilote.pids[1], signal.SIGKILL)
            threading.Thread(target=tuer, daemon=True).start()
            t = time.monotonic()
            j = asyncio.run(pilote.lancer())
            self.assertLess(time.monotonic() - t, 120)
            L = [json.loads(l) for l in open(j)]
            inv = [l for l in L if l["type"] == "palier" and l["evenement"] == "invalide"]
            self.assertTrue(inv and "travailleur 1 mort" in inv[0]["raison"])
            p = analyser(j)["paliers"][0]
            self.assertFalse(p["conditions"]["generateur"])
            self.assertFalse(p["valide"])
        finally:
            serveur.terminate()
            serveur.wait(10)


class TestFusion(unittest.TestCase):
    def test_ligne_tronquee(self):
        from charge.moteur_multi import fusionner_journaux
        d = tempfile.mkdtemp()
        pr, a, b, out = (os.path.join(d, x) for x in ("pilote.jsonl", "a.jsonl", "b.jsonl", "journal.jsonl"))
        # le ramasse-miettes du pilote a écrit avant l'en-tête : l'en-tête reste la première ligne de la fusion
        open(pr, "w").write('{"type":"gc","t":0.1}\n{"type":"seance","t":0.0}\n{"type":"prevue","numero":0,"prevu":1.0}\n{"type":"fin","t":9.0}\n')
        open(a, "w").write('{"type":"tour","fin":2.0}\n{"type":"appel","fin":3.0}\n{"type":"conv')    # tronquée
        open(b, "w").write('{"type":"tour","fin":1.5}\n')
        st = fusionner_journaux(pr, [a, b, os.path.join(d, "absent.jsonl")], out)
        L = [json.loads(l) for l in open(out)]
        self.assertEqual([l["type"] for l in L], ["seance", "gc", "prevue", "tour", "tour", "appel", "incident", "fin"])
        self.assertEqual(st["tronquees"], 1)
        self.assertTrue(os.path.exists(a) and os.path.exists(b))       # les sources sont gardées


if __name__ == "__main__":
    unittest.main()
