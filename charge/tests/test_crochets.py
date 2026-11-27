"""Les crochets d'observation de vLLM (charge/crochets_vllm.py) et leurs analyses (charge/cloture.py) : la durée de chaque
pas, le détail de chaque requête joint au routeur, l'état de la carte (analyse v9 du 17/11, § 8, points 2, 4 et 6)."""
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

from charge import cloture as c
from charge import crochets_vllm as cv

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAUX_PAQUETS = os.path.join(DEPOT, "pod", "a-sec-h100", "faux-paquets")


def port_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def attendre(url, n=100):
    for _ in range(n):
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    raise RuntimeError(url)


def lignes(d, prefixe):
    return [json.loads(l) for f in sorted(os.listdir(d)) if f.startswith(prefixe) for l in open(os.path.join(d, f))]


ARGS = ("", 7, 1, 512, 30, 30, 19.84, "", "GPU", 41.5, "")
MSG = ("%sIteration(%d): %d context requests, %d context tokens, %d generation requests, %d generation tokens, "
       "iteration elapsed time: %.2f ms%s, %s KV cache usage: %.1f%%%s")


class Filtre(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.drapeau = os.path.join(self.d, "actif")
        open(self.drapeau, "w").close()
        cv.installer(self.d, self.drapeau)
        self.lg = logging.getLogger(cv.LOGGER_ITERATIONS)
        self.lg.setLevel(logging.INFO)
        self.vus = []
        h = logging.Handler()
        h.emit = lambda r: self.vus.append(r.getMessage())
        self.h = h
        logging.getLogger("vllm.v1").addHandler(h)

    def tearDown(self):
        logging.getLogger("vllm.v1").removeHandler(self.h)
        for f in list(self.lg.filters):
            self.lg.removeFilter(f)
        cv.ETAT = None
        shutil.rmtree(self.d)

    def test_le_pas_va_au_fichier_et_quitte_le_journal(self):
        self.lg.info(MSG, *ARGS)
        self.lg.info("Avg prompt throughput: 1.0 tokens/s")
        L = lignes(self.d, "iterations-")
        self.assertEqual(len(L), 1)
        self.assertEqual((L[0]["n"], L[0]["ctx_tok"], L[0]["gen_req"], L[0]["ms"], L[0]["kv_pc"]), (7, 512, 30, 19.84, 41.5))
        self.assertAlmostEqual(L[0]["t"], time.time(), delta=5)           # heure murale, à la microseconde
        self.assertEqual(self.vus, ["Avg prompt throughput: 1.0 tokens/s"])  # le reste du journal de vLLM est intact

    def test_sans_drapeau_rien_n_est_ecrit(self):
        os.remove(self.drapeau)
        cv.ETAT._vu = 0.0
        self.lg.info(MSG, *ARGS)
        self.assertEqual(lignes(self.d, "iterations-"), [])
        self.assertEqual(self.vus, [])                                     # ni dans le fichier, ni dans vllm.log

    def test_une_erreur_n_arrete_rien(self):
        self.lg.info(MSG, "", "pas un nombre", 1, 2, 3, 4, "x", "", "GPU", "y", "")
        self.assertTrue([f for f in os.listdir(self.d) if f.startswith("crochets-")])


class Patch(unittest.TestCase):
    """Le crochet des traces se pose sur le module à son import (chemin d'import réel, sans l'importer lui-même)."""

    def test_import_puis_trace(self):
        d = tempfile.mkdtemp()
        try:
            pk = os.path.join(d, "paquet_crochet_test")
            os.makedirs(pk)
            open(os.path.join(pk, "__init__.py"), "w").close()
            shutil.copy(os.path.join(FAUX_PAQUETS, "vllm", "v1", "engine", "output_processor.py"), os.path.join(pk, "output_processor.py"))
            sys.path.insert(0, d)
            ancien = cv.CIBLE_TRACES
            cv.CIBLE_TRACES = "paquet_crochet_test.output_processor"
            try:
                cv.installer(d, None)
                import paquet_crochet_test.output_processor as op
                o = op.OutputProcessor()
                self.assertTrue(o.tracing_enabled and op.OutputProcessor._crochet_traces)
                m = time.monotonic()
                o.terminer("cmpl-rabc123456789-0", time.time() - 0.5, m - 0.5, m - 0.4, m - 0.1, m, 1200, 40)
                L = lignes(d, "traces-")
                self.assertEqual(len(L), 1)
                self.assertEqual((L[0]["id"], L[0]["prompt"], L[0]["generes"]), ("cmpl-rabc123456789-0", 1200, 40))
                self.assertAlmostEqual(L[0]["premier"] + L[0]["mono_vers_mur"], time.time() - 0.1, delta=0.5)
            finally:
                cv.CIBLE_TRACES = ancien
                sys.path.remove(d)
                sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, cv._Apres)]
                sys.modules.pop("paquet_crochet_test.output_processor", None)
                sys.modules.pop("paquet_crochet_test", None)
                cv.ETAT = None
        finally:
            shutil.rmtree(d)


class BoutEnBout(unittest.TestCase):
    """Le faux vLLM avec les crochets posés comme sur la machine (sitecustomize), derrière le vrai routeur (--traces) :
    chaque pas est écrit, chaque requête jointe au routeur."""

    def test_pas_et_requetes(self):
        d = tempfile.mkdtemp()
        procs = []
        try:
            cr, svc = os.path.join(d, "crochets"), os.path.join(d, "services-temoin", "service")
            os.makedirs(svc)
            cv.poser(cr)
            actif = os.path.join(d, "actif")
            open(actif, "w").close()
            pa, pr = port_libre(), port_libre()
            env = dict(os.environ, CHARGE_CROCHETS=svc, CHARGE_CROCHETS_ACTIF=actif, PYTHONPATH=os.pathsep.join([cr, DEPOT, FAUX_PAQUETS]))
            procs.append(subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(pa), "--vitesse", "20", "--iterations"],
                                          env=env, cwd=DEPOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            rt = os.path.join(d, "services-temoin", "routeur-traces.jsonl")
            procs.append(subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(pr), "--amont", f"http://127.0.0.1:{pa}",
                                           "--traces", rt, "--traces-actif", actif], cwd=DEPOT,
                                          env=dict(os.environ, PYTHONPATH=DEPOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            attendre(f"http://127.0.0.1:{pa}/health")
            attendre(f"http://127.0.0.1:{pr}/health")
            t0 = time.time()
            for k in range(4):
                corps = json.dumps({"model": "faux", "prompt": list(range(200 + k)), "max_tokens": 6, "min_tokens": 6, "ignore_eos": True,
                                    "stream": True}).encode()
                r = urllib.request.Request(f"http://127.0.0.1:{pr}/v1/completions", corps, {"Content-Type": "application/json", "X-Conversation": f"c{k}"})
                self.assertIn("[DONE]", urllib.request.urlopen(r, timeout=30).read().decode())
            time.sleep(0.5)
            t1 = time.time()
            it = c.iterations_fenetre(c.services_par_instance(d), t0, t1)
            self.assertGreaterEqual(it["instances"]["1"]["pas"], 6)
            self.assertTrue(it["instances"]["1"]["duree_ms_p50"] > 0)
            tr = c.traces_fenetre(c.services_par_instance(d), [rt], t0, t1)
            self.assertEqual((tr["requetes_routeur"], tr["jointes"]), (4, 4))
            for n in ("file du moteur", "vers vLLM, HTTP, gabarit, découpage", "1er token → 1er octet au routeur"):
                self.assertIn(n, tr["postes"])
            self.assertGreaterEqual(tr["postes"]["premier octet vu par le routeur"]["p50_ms"], tr["postes"]["file du moteur"]["p50_ms"])
        finally:
            for p in procs:
                p.terminate()
                p.wait(10)
            shutil.rmtree(d)


class Analyses(unittest.TestCase):
    def test_alternance_des_pas(self):
        with tempfile.TemporaryDirectory() as d:
            for k, dec in ((1, 0.0), (2, 0.010)):
                s = os.path.join(d, "services-temoin", "service" + ("" if k == 1 else f"-{k}"))
                os.makedirs(s)
                with open(os.path.join(s, "iterations-1.jsonl"), "w") as f:
                    for n in range(100):   # chaque instance : un pas de 10 ms toutes les 20 ms, décalées de 10 ms
                        f.write(json.dumps({"t": 1000 + dec + 0.020 * n + 0.010, "n": n, "ctx_req": 0, "ctx_tok": 0, "gen_req": 30,
                                            "gen_tok": 30 + n % 5, "ms": 10.0, "factice": False, "kv_pc": 1}) + "\n")
            it = c.iterations_fenetre(c.services_par_instance(d), 1000.0, 1002.0)
            self.assertEqual(it["instances"]["1"]["periode_ms_p50"], 20.0)
            self.assertEqual(it["instances"]["2"]["duree_ms_p50"], 10.0)
            self.assertAlmostEqual(it["recoupement_des_pas"]["part_recouvrement"], 0.0, places=3)
            self.assertGreater(it["recoupement_des_pas"]["part_un_seul_moteur"], 0.95)
            self.assertAlmostEqual(it["instances"]["1"]["part_du_temps_dans_un_pas"], 0.5, places=2)

    def test_etat_de_la_carte(self):
        q = ("    Compute Mode                          : Default\n    Processes\n        Process ID   : 5001\n"
             "            Type                          : C\n            Name                          : python3\n")
        e = c.etat_carte(q)
        self.assertEqual((e["mode_de_calcul"], e["types_de_processus"], e["mps_hote"]), (["Default"], ["C"], False))
        m = q.replace(": C\n", ": M+C\n") + "            Name : nvidia-cuda-mps-server\n"
        self.assertTrue(c.etat_carte(m)["mps_hote"])                   # un MPS sans notre démon : celui de l'hôte
        self.assertFalse(c.etat_carte(m, demon_lance=True)["mps_hote"])
        self.assertTrue(c.etat_carte(q + "== tubes MPS\n/tmp/nvidia-mps\n")["mps_hote"])


if __name__ == "__main__":
    unittest.main()
