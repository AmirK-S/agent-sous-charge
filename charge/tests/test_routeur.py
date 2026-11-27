"""Le routeur de la séance « folie 2 » (charge/routeur.py) : une conversation toujours sur la même instance, le flux rendu
tel quel, les métriques réunies ; contre deux faux agents.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_routeur
"""
import collections
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

from charge.routeur import instance_de, reunir_metriques


def port_libre():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def attendre(url):
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=1); return
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    raise AssertionError(f"{url} muet")


class TestRegles(unittest.TestCase):
    def test_meme_conversation_meme_instance(self):
        vus = {instance_de({"x-conversation": f"S1-a#{k}@3"}, {}, 2) for k in [7] * 20}
        self.assertEqual(len(vus), 1)
        tous = collections.Counter(instance_de({"x-conversation": f"c{k}"}, {}, 2) for k in range(400))
        self.assertTrue(150 < tous[0] < 250, tous)                       # réparties à peu près moitié-moitié

    def test_sans_en_tete_le_debut_du_prompt(self):
        p = list(range(6000))
        self.assertEqual(instance_de({}, {"prompt": p + [1, 2]}, 2), instance_de({}, {"prompt": p + [9, 9, 9]}, 2))

    def test_robots_en_direct_la_conversation_reste_sur_son_instance(self):
        # le message système (≈ 14 500 caractères, bloc session à la fin) puis la conversation qui grandit : la clé ne
        # doit dépendre que du système (17/11 : elle changeait à chaque tour, une conversation sautait d'instance)
        def systeme(ref):
            return {"role": "system", "content": "règlement " * 1400 + f"\n<session>\nRéférence de session : {ref}\n</session>"}
        for ref in ("A1", "B2", "C3", "D4"):
            m, vus = [systeme(ref), {"role": "assistant", "content": "Bonjour"}], set()
            for t in range(8):
                m = m + [{"role": "user", "content": "bonjour " * 20}, {"role": "assistant", "content": "réponse " * 40}]
                vus.add(instance_de({}, {"messages": m}, 2))
            self.assertEqual(len(vus), 1, ref)
        tous = collections.Counter(instance_de({}, {"messages": [systeme(f"R{k}")]}, 2) for k in range(400))
        self.assertTrue(150 < tous[0] < 250, tous)

    def test_metriques_reunies(self):
        a = '# HELP x\nvllm:num_requests_running{e="0"} 3\nvllm:kv_cache_usage_perc{e="0"} 0.2\n'
        b = 'vllm:num_requests_running{e="0"} 5\nvllm:kv_cache_usage_perc{e="0"} 0.4\n'
        r = reunir_metriques([a, b])
        self.assertIn('vllm:num_requests_running{e="0"} 8', r)
        self.assertIn('vllm:kv_cache_usage_perc{e="0"} 0.3', r)
        self.assertIn("# HELP x", r)


class TestContreDeuxFauxAgents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.ports = [port_libre(), port_libre()]
        cls.journaux = [os.path.join(cls.d, f"requetes-{k}.jsonl") for k in range(2)]
        cls.agents = [subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(p), "--vitesse", "20",
                                        "--journal-requetes", j], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                      for p, j in zip(cls.ports, cls.journaux)]
        cls.port = port_libre()
        cls.routeur = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(cls.port), "--amont",
                                        ",".join(f"http://127.0.0.1:{p}" for p in cls.ports)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for p in cls.ports:
            attendre(f"http://127.0.0.1:{p}/health")
        attendre(f"http://127.0.0.1:{cls.port}/health")

    @classmethod
    def tearDownClass(cls):
        for p in cls.agents + [cls.routeur]:
            p.terminate(); p.wait(10)

    def envoyer(self, conv, prompt):
        corps = json.dumps({"model": "faux", "prompt": prompt, "max_tokens": 5, "min_tokens": 5, "ignore_eos": True,
                            "stream": True, "stream_options": {"include_usage": True}}).encode()
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/completions", corps,
                                   {"Content-Type": "application/json", "X-Conversation": conv})
        return urllib.request.urlopen(r, timeout=30).read().decode()

    def test_affinite_et_flux(self):
        for k in range(12):
            for appel in range(3):
                texte = self.envoyer(f"conv-{k}", list(range(100 + appel * 10)) + [k])
                self.assertIn("data: [DONE]", texte)
                self.assertIn('"usage"', texte)
        par = [[json.loads(l)["prompt"][-1] for l in open(j)] if os.path.exists(j) else [] for j in self.journaux]
        for k in range(12):
            ou = [i for i in (0, 1) if k in par[i]]
            self.assertEqual(len(ou), 1, f"la conversation {k} est passée par {ou}")
            self.assertEqual(par[ou[0]].count(k), 3)
        self.assertTrue(par[0] and par[1], "les deux instances servent")
        etat = json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/routeur"))
        self.assertEqual(sum(etat["conversations"].values()), 12)

    def test_metriques_des_deux(self):
        m = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/metrics").read().decode()
        self.assertIn("vllm:num_requests_running", m)
        self.assertIn("# routeur instances lues 2/2", m)   # (location 1 du 22/11) la somme partielle se reconnaît


class TestPlusieursProcessus(TestContreDeuxFauxAgents):
    """Les mêmes essais, le routeur en trois processus (21/11) ; en plus : /routeur réunit les trois (conversations
    distinctes comptées une fois, mesures additionnées), les traces des trois dans un seul fichier, un processus tué est
    relancé, le superviseur arrêté emporte tous ses processus."""
    PROCESSUS = 3

    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.ports = [port_libre(), port_libre()]
        cls.journaux = [os.path.join(cls.d, f"requetes-{k}.jsonl") for k in range(2)]
        cls.traces = os.path.join(cls.d, "routeur-traces.jsonl")
        cls.agents = [subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(p), "--vitesse", "20",
                                        "--journal-requetes", j], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                      for p, j in zip(cls.ports, cls.journaux)]
        cls.port = port_libre()
        cls.routeur = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(cls.port), "--amont",
                                        ",".join(f"http://127.0.0.1:{p}" for p in cls.ports), "--mesures", "--traces", cls.traces,
                                        "--processus", str(cls.PROCESSUS)],
                                       stdout=subprocess.DEVNULL, stderr=open(os.path.join(cls.d, "routeur.log"), "w"))
        for p in cls.ports:
            attendre(f"http://127.0.0.1:{p}/health")
        attendre(f"http://127.0.0.1:{cls.port}/health")

    def enfants(self):
        import psutil
        out = []
        for p in psutil.Process(self.routeur.pid).children():
            try:
                if p.status() != psutil.STATUS_ZOMBIE and "resource_tracker" not in " ".join(p.cmdline()):
                    out.append(p)
            except psutil.Error:
                pass
        return out

    def test_affinite_et_flux(self):
        super().test_affinite_et_flux()
        etat = json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/routeur"))
        self.assertEqual((etat["processus"]["vivants"], etat["processus"]["morts"], etat["incomplet"]), (self.PROCESSUS, 0, False))
        self.assertEqual(sum(etat["requetes"].values()), sum(etat["requetes_par_processus"].values()))
        self.assertGreaterEqual(sum(etat["requetes"].values()), 36)
        # les conversations distinctes : redemandées, elles ne changent pas (chaque neuve n'est remise qu'une fois)
        self.assertEqual(json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/routeur"))["conversations"], etat["conversations"])
        n_e2e = sum(v.get("n_e2e", 0) for v in etat["mesures"].values())
        self.assertEqual(n_e2e, sum(etat["requetes"].values()))
        lignes = [json.loads(l) for l in open(self.traces)]
        self.assertEqual(len({l["id"] for l in lignes}), len(lignes))
        self.assertEqual(len(lignes), sum(etat["requetes"].values()))

    def test_relance_et_arret(self):
        avant = self.enfants()
        self.assertEqual(len(avant), self.PROCESSUS)
        for k in range(6):
            self.envoyer(f"avant-relance-{k}", [5, 6, 7])
        time.sleep(1.5)   # chaque processus envoie ses comptes au superviseur chaque seconde
        total_avant = sum(json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/routeur"))["requetes"].values())
        avant[0].kill()
        for _ in range(100):
            time.sleep(0.1)
            maintenant = self.enfants()
            if len(maintenant) == self.PROCESSUS and avant[0].pid not in {p.pid for p in maintenant}:
                break
        self.assertEqual(len(self.enfants()), self.PROCESSUS)
        self.assertIn("mort (code -9), relancé", open(os.path.join(self.d, "routeur.log")).read())
        attendre(f"http://127.0.0.1:{self.port}/health")
        self.assertIn("data: [DONE]", self.envoyer("apres-relance", [1, 2, 3]))
        time.sleep(1.5)
        etat = json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/routeur"))
        self.assertEqual(etat["processus"]["morts"], 1)
        self.assertEqual(sum(etat["requetes"].values()), total_avant + 1, "les comptes du processus tué sont gardés")
        # SIGTERM reçu directement (l'arrêt d'un arbre) : ce processus n'est pas relancé
        self.enfants()[0].terminate()
        time.sleep(2.5)
        self.assertEqual(len(self.enfants()), self.PROCESSUS - 1)
        self.assertIn("arrêté proprement, non relancé", open(os.path.join(self.d, "routeur.log")).read())

    @classmethod
    def tearDownClass(cls):
        import psutil
        enfants = psutil.Process(cls.routeur.pid).children(recursive=True)
        super().tearDownClass()
        _, vivants = psutil.wait_procs(enfants, timeout=15)
        assert not vivants, f"processus du routeur encore vivants : {vivants}"


class TestConnexions(unittest.TestCase):
    """Les déconnexions de l'essai LFM2 (21/11) : une connexion inactive vit moins longtemps côté routeur que côté vLLM
    (5 s) ; seule une connexion qui ne s'établit pas est retentée ; une requête partie n'est jamais renvoyée."""

    def test_reglages_du_client(self):
        from charge import routeur as R
        self.assertLess(R.EXPIRATION_DEFAUT_S, 5.0 / 2)    # au moins 2,5 s de marge sur VLLM_HTTP_TIMEOUT_KEEP_ALIVE

    def amont_qui_coupe(self, compte):
        """Un amont qui lit chaque requête puis referme sans répondre (la requête est partie)."""
        import threading
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(16)

        def servir():
            while True:
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                donnees = b""
                while b"\r\n\r\n" not in donnees:
                    m = c.recv(65536)
                    if not m:
                        break
                    donnees += m
                if donnees.startswith(b"POST"):
                    compte.append(1)
                c.close()
        threading.Thread(target=servir, daemon=True).start()
        return s

    def test_requete_partie_jamais_renvoyee_et_connexion_refusee_retentee(self):
        compte = []
        coupe = self.amont_qui_coupe(compte)
        ferme = port_libre()   # rien n'écoute : ConnectError, la requête n'est jamais partie
        port = port_libre()
        d = tempfile.mkdtemp()
        r = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(port), "--amont",
                              f"http://127.0.0.1:{coupe.getsockname()[1]},http://127.0.0.1:{ferme}"],
                             stdout=subprocess.DEVNULL, stderr=open(os.path.join(d, "routeur.log"), "w"))
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/routeur", timeout=1); break
                except Exception:  # noqa: BLE001
                    time.sleep(0.1)
            from charge.routeur import instance_de
            convs = {}
            for k in range(40):
                convs.setdefault(instance_de({"x-conversation": f"k{k}"}, {}, 2), f"k{k}")
            for i, conv in sorted(convs.items()):
                corps = json.dumps({"prompt": [1, 2], "stream": True}).encode()
                q = urllib.request.Request(f"http://127.0.0.1:{port}/v1/completions", corps,
                                           {"Content-Type": "application/json", "X-Conversation": conv})
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.urlopen(q, timeout=30)
                self.assertEqual(e.exception.code, 500)
            time.sleep(0.3)
            self.assertEqual(len(compte), 1, "la requête partie vers l'amont qui coupe n'a été envoyée qu'une fois")
            etat = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/routeur"))
            # l'amont referme après avoir lu : fin de flux (RemoteProtocolError) ou remise à zéro (ReadError), une fois
            self.assertEqual(sum(etat["erreurs"]["0"].values()), 1)
            self.assertIn(next(iter(etat["erreurs"]["0"])), ("envoi:RemoteProtocolError", "envoi:ReadError"))
            self.assertEqual(etat["erreurs"]["1"], {"envoi:ConnectError": 1})
        finally:
            r.terminate(); r.wait(10); coupe.close()


class TestRegistre(unittest.TestCase):
    """Le registre du superviseur (relecture de Sol du 21/11, B1 et B2) : un processus mort garde ses comptes, un
    instantané ancien ne remplace jamais un plus récent, les conversations renvoyées ne comptent qu'une fois, un vivant
    sans envoi récent rend le relevé « incomplet »."""

    def test_registre(self):
        from charge.routeur import Registre
        r = Registre("reuseport")
        r.vivants = {1, 2}
        r.recevoir({"etats": [{"pid": 1, "seq": 2, "requetes": {"0": 10}, "neuves": {"0": ["a", "b"]}},
                              {"pid": 2, "seq": 1, "requetes": {"1": 4}, "neuves": {"1": ["c"]}}]})
        r.recevoir({"etats": [{"pid": 1, "seq": 1, "requetes": {"0": 3}, "neuves": {"0": ["a"]}}]})   # plus ancien, renvoi
        d = r.recevoir({"etats": [], "rapport": True})
        self.assertEqual((d["requetes"], d["conversations"], d["incomplet"]), ({"0": 10, "1": 4}, {"0": 2, "1": 1}, False))
        r.vivants = {1, 3}   # 2 est mort (relancé en 3, pas encore d'envoi) : ses comptes restent, le relevé est incomplet
        d = r.rapport()
        self.assertEqual((d["requetes"], d["processus"]["morts"], d["processus"]["en_retard"], d["incomplet"]),
                         ({"0": 10, "1": 4}, 1, 1, True))
        r.recevoir({"etats": [{"pid": 3, "seq": 1, "requetes": {"1": 1}}]})
        d = r.rapport()
        self.assertEqual((d["requetes"], d["incomplet"]), ({"0": 10, "1": 5}, False))


class TestAccuses(unittest.TestCase):
    def test_deux_accuses_entrelaces(self):
        """(deuxième relecture de Sol, B1) deux instantanés pris avant leurs accusés, une conversation neuve entre les deux
        accusés : elle reste en attente (l'accusé retire par identité, pas par position)."""
        from charge.routeur import application
        app = application(["http://127.0.0.1:9"], etat_dir=tempfile.mkdtemp())
        e, inst, acq = app.state.etat, app.state.instantane, app.state.acquitter
        e["neuves"]["0"].add("a")
        d1, d2 = inst(), inst()
        acq(d1)
        e["neuves"]["0"].add("b")
        acq(d2)
        self.assertEqual(e["neuves"]["0"], {"b"})
        self.assertEqual(inst()["neuves"], {"0": ["b"]})


class TestFusion(unittest.TestCase):
    def test_fusion(self):
        from charge.routeur import fusionner_etats
        f = fusionner_etats([{"requetes": {"0": 2, "1": 1}, "erreurs": {"0": {"envoi:ReadError": 1}}, "conversations": {"0": ["a", "b"]},
                              "mesures": {"0": {"somme_e2e": 1.0, "n_e2e": 2, "max_e2e": 0.7}}},
                             {"requetes": {"0": 3}, "erreurs": {"0": {"envoi:ReadError": 2}}, "conversations": {"0": ["b", "c"], "1": ["d"]},
                              "mesures": {"0": {"somme_e2e": 0.5, "n_e2e": 1, "max_e2e": 0.5}}}])
        self.assertEqual(f["requetes"], {"0": 5, "1": 1})
        self.assertEqual(f["erreurs"], {"0": {"envoi:ReadError": 3}})
        self.assertEqual({k: len(v) for k, v in f["conversations"].items()}, {"0": 3, "1": 1})
        self.assertEqual(f["mesures"]["0"], {"somme_e2e": 1.5, "n_e2e": 3, "max_e2e": 0.7})


if __name__ == "__main__":
    unittest.main()
