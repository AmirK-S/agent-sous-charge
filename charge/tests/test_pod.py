"""Tests à sec des outils de sécurité du pod (minuterie, manifeste, copie), sur le Mac, sans location.

  python -m unittest charge.tests.test_pod -v
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
POD = os.path.join(os.path.dirname(ICI), "pod")


class Metriques:
    """Faux /metrics de vLLM dont on règle les compteurs."""

    def __init__(self):
        self.succes, self.en_cours = 0, 0
        etat = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                corps = (f'vllm:request_success_total{{engine="0"}} {etat.succes}\n'
                         f'vllm:num_requests_running{{engine="0"}} {etat.en_cours}\n'
                         f'vllm:num_requests_waiting{{engine="0"}} 0\n').encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(corps)

            def log_message(self, *a):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def fermer(self):
        self.serveur.shutdown()


def minuterie(tmp, metriques, simulation=True, chemin=None, **env):
    e = {**os.environ, "SIMULATION": "1" if simulation else "0", "PERIODE_S": "1", "VLLM_URL": metriques.url,
         "DELAI_AVANT_SUPPRESSION_S": "0",
         "FICHIER_ACTIVITE": os.path.join(tmp, "activite"), "FICHIER_ETAT": os.path.join(tmp, "etat"),
         "FICHIER_SIMULATION": os.path.join(tmp, "supprime"), **env}
    if chemin:
        e["PATH"] = chemin + os.pathsep + e["PATH"]
    return subprocess.Popen(["bash", os.path.join(POD, "minuterie.sh")], env=e, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)


class TestMinuterie(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.m = Metriques()

    def tearDown(self):
        self.m.fermer()

    def test_inactivite(self):
        t = time.time()
        p = minuterie(self.tmp, self.m, DUREE_MAX_MIN="5", INACTIVITE_MIN="0.05")  # 3 s sans requête
        sortie, _ = p.communicate(timeout=20)
        self.assertIn("aucune requête", open(os.path.join(self.tmp, "supprime")).read())
        self.assertLess(time.time() - t, 8)
        self.assertIn("SIMULATION", sortie)

    def test_activite_vllm_garde_en_vie_puis_duree_max(self):
        p = minuterie(self.tmp, self.m, DUREE_MAX_MIN="0.15", INACTIVITE_MIN="0.05")  # 9 s max, 3 s d'inactivité
        t = time.time()
        while p.poll() is None and time.time() - t < 20:
            self.m.succes += 1  # une requête finie par seconde
            time.sleep(0.5)
        self.assertIn("durée maximale", open(os.path.join(self.tmp, "supprime")).read())
        self.assertGreaterEqual(time.time() - t, 8)

    def test_requetes_en_cours_et_fichier_activite(self):
        self.m.en_cours = 3  # une longue génération, compteurs immobiles : pas inactif
        p = minuterie(self.tmp, self.m, DUREE_MAX_MIN="0.12", INACTIVITE_MIN="0.05")
        p.communicate(timeout=20)
        self.assertIn("durée maximale", open(os.path.join(self.tmp, "supprime")).read())
        self.m.en_cours = 0
        os.remove(os.path.join(self.tmp, "supprime"))
        p = minuterie(self.tmp, self.m, DUREE_MAX_MIN="0.12", INACTIVITE_MIN="0.05")
        t = time.time()
        while p.poll() is None and time.time() - t < 20:
            open(os.path.join(self.tmp, "activite"), "a").close()
            os.utime(os.path.join(self.tmp, "activite"))
            time.sleep(0.5)
        self.assertIn("durée maximale", open(os.path.join(self.tmp, "supprime")).read())

    def test_fin_absolue_l_emporte_et_destruction_sans_copie(self):
        # la durée dit 5 min, la fin absolue dit « détruite dans 4 s » : la fin de séance part tout de suite, l'attente
        # de la copie est coupée à la fin absolue, et sans copie la machine est détruite (pas arrêtée avec son disque)
        fin = os.path.join(self.tmp, "FIN")
        t = time.time()
        p = minuterie(self.tmp, self.m, DUREE_MAX_MIN="5", INACTIVITE_MIN="5", FIN_ABSOLUE_EPOCH=str(int(t) + 4),
                      ATTENTE_COPIE_MAX_S="600", DESTRUCTION_S="1", FICHIER_FIN=fin, FICHIER_COPIE_OK=os.path.join(self.tmp, "COPIE_OK"),
                      MINUTERIE_SANS_COPIE="detruire")
        sortie, _ = p.communicate(timeout=30)
        self.assertTrue(os.path.exists(fin))
        self.assertLess(time.time() - t, 12)
        self.assertIn("DESTRUCTION quand même", sortie)
        self.assertNotIn("arret", open(os.path.join(self.tmp, "supprime")).read())

    def test_vraie_suppression_appelle_runpodctl(self):
        faux = os.path.join(self.tmp, "bin")
        os.makedirs(faux)
        with open(os.path.join(faux, "runpodctl"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" > {self.tmp}/appel\nexit 0\n')
        os.chmod(os.path.join(faux, "runpodctl"), 0o755)
        p = minuterie(self.tmp, self.m, simulation=False, chemin=faux, DUREE_MAX_MIN="5", INACTIVITE_MIN="0.03",
                      RUNPOD_POD_ID="pod-essai")
        sortie, _ = p.communicate(timeout=20)
        self.assertEqual(open(os.path.join(self.tmp, "appel")).read().strip(), "remove pod pod-essai")
        self.assertIn("supprimé par runpodctl", sortie)

    def test_echec_de_suppression_reessaie(self):
        faux = os.path.join(self.tmp, "bin")
        os.makedirs(faux)
        with open(os.path.join(faux, "runpodctl"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.tmp}/appels\nexit 1\n')
        os.chmod(os.path.join(faux, "runpodctl"), 0o755)
        p = minuterie(self.tmp, self.m, simulation=False, chemin=faux, DUREE_MAX_MIN="5", INACTIVITE_MIN="0.03",
                      RUNPOD_POD_ID="pod-essai")
        time.sleep(6)
        self.assertIsNone(p.poll())  # ne s'arrête pas en silence
        p.kill()
        sortie = p.communicate()[0]
        appels = open(os.path.join(self.tmp, "appels")).read()
        self.assertIn("remove pod pod-essai", appels)
        self.assertIn("stop pod pod-essai", appels)
        self.assertIn("ÉCHEC de la suppression", sortie)


class TestMinuterieRaisonEtUnicite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.m = Metriques()

    def tearDown(self):
        self.m.fermer()

    def test_raison_ecrite_avant_la_suppression(self):
        raison = os.path.join(self.tmp, "raison.txt")
        p = minuterie(self.tmp, self.m, DUREE_MAX_MIN="5", INACTIVITE_MIN="0.03", FICHIER_RAISON=raison,
                      DELAI_AVANT_SUPPRESSION_S="3")
        t = time.time()
        while not os.path.exists(raison) and time.time() - t < 15:
            time.sleep(0.2)
        self.assertTrue(os.path.exists(raison))
        self.assertIn("aucune requête", open(raison).read())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "supprime")))  # la suppression attend encore
        p.communicate(timeout=20)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "supprime")))

    def test_un_seul_exemplaire(self):
        pid = os.path.join(self.tmp, "minuterie.pid")
        p1 = minuterie(self.tmp, self.m, DUREE_MAX_MIN="5", INACTIVITE_MIN="5", FICHIER_PID=pid)
        time.sleep(2)
        if not os.path.exists("/proc"):  # macOS : pas de /proc, la vérification du nom du processus n'est pas possible
            p1.kill(); p1.communicate()
            self.skipTest("garde à un exemplaire vérifiée par /proc (Linux seulement)")
        p2 = minuterie(self.tmp, self.m, DUREE_MAX_MIN="5", INACTIVITE_MIN="5", FICHIER_PID=pid)
        sortie2, _ = p2.communicate(timeout=10)
        self.assertIn("tourne déjà", sortie2)
        self.assertEqual(open(pid).read().strip(), str(p1.pid))
        p1.kill(); p1.communicate()


class FausseApiVast:
    """Imite DELETE /api/v0/instances/{id} de Vast ; les premières réponses peuvent être des 429."""

    def __init__(self, refus=0):
        self.requetes, self.refus = [], refus
        etat = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_DELETE(self):
                etat.requetes.append((self.path, self.headers.get("Authorization")))
                if etat.refus > 0:
                    etat.refus -= 1
                    code, corps = 429, {"success": False, "error": "rate_limit_exceeded"}
                else:
                    code, corps = 200, {"success": True, "msg": "Instance destroyed successfully"}
                b = json.dumps(corps).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}/api/v0"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()


class TestMinuterieVast(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.m = Metriques()

    def tearDown(self):
        self.m.fermer()

    def test_detruit_l_instance_avec_la_cle_de_l_instance(self):
        api = FausseApiVast()
        p = minuterie(self.tmp, self.m, simulation=False, DUREE_MAX_MIN="5", INACTIVITE_MIN="0.03",
                      CONTAINER_ID="4242", CONTAINER_API_KEY="cle-instance", VAST_API=api.url, RUNPOD_POD_ID="")
        sortie, _ = p.communicate(timeout=20)
        self.assertEqual(api.requetes, [("/api/v0/instances/4242", "Bearer cle-instance")])
        self.assertIn("loueur vast", sortie)  # reconnu tout seul
        self.assertIn("détruite par l'API de Vast", sortie)
        self.assertEqual(p.returncode, 0)

    def test_limite_de_debit_puis_reussite(self):
        api = FausseApiVast(refus=1)
        p = minuterie(self.tmp, self.m, simulation=False, DUREE_MAX_MIN="5", INACTIVITE_MIN="0.03", REESSAI_S="1",
                      CONTAINER_ID="4242", CONTAINER_API_KEY="cle-instance", VAST_API=api.url)
        sortie, _ = p.communicate(timeout=30)
        self.assertEqual(len(api.requetes), 2)
        self.assertIn("HTTP 429", sortie)
        self.assertIn("détruite par l'API de Vast", sortie)

    def test_api_injoignable_puis_cli_vastai(self):
        faux = os.path.join(self.tmp, "bin")
        os.makedirs(faux)
        with open(os.path.join(faux, "vastai"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {self.tmp}/appels\nexit 0\n')
        os.chmod(os.path.join(faux, "vastai"), 0o755)
        p = minuterie(self.tmp, self.m, simulation=False, chemin=faux, DUREE_MAX_MIN="5", INACTIVITE_MIN="0.03",
                      CONTAINER_ID="4242", CONTAINER_API_KEY="cle-instance", VAST_API="http://127.0.0.1:9/api/v0")
        sortie, _ = p.communicate(timeout=40)
        self.assertEqual(open(os.path.join(self.tmp, "appels")).read().strip(),
                         "destroy instance 4242 --api-key cle-instance")
        self.assertIn("détruite par vastai", sortie)


class TestManifeste(unittest.TestCase):
    def lancer(self, profil, vcpu=20, ram=251):
        return subprocess.run([sys.executable, os.path.join(POD, "manifeste.py"), "--nvidia-smi",
                               os.path.join(ICI, "faux_smi.py"), "--vcpu", str(vcpu), "--ram-gio", str(ram)],
                              env={**os.environ, "FAUX_SMI": profil}, capture_output=True, text=True)

    def test_profils(self):
        self.assertEqual(self.lancer("sxm").returncode, 0)
        for profil, cle in (("pcie", "h100_sxm"), ("bridee", "puissance_700w"), ("cuda12", "cuda_13"), ("deux", "une_seule_carte")):
            r = self.lancer(profil)
            self.assertEqual(r.returncode, 1, profil)
            self.assertFalse(json.loads(r.stdout)["controles"][cle], profil)
        r = self.lancer("sxm", vcpu=8, ram=41)
        self.assertEqual(r.returncode, 1)
        self.assertIn("vcpu_16", r.stderr)

    def test_entete_sans_cuda(self):
        # 09/11 : vraie H100 conforme, pilote 615.71, rendue à tort parce que l'en-tête n'avait plus « CUDA Version: ».
        r = self.lancer("sans_entete")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pilote 615.71.09", json.loads(r.stdout)["sources"]["cuda"])
        # un vieux pilote sans en-tête lisible reste refusé
        r = self.lancer("sans_entete_vieux")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(json.loads(r.stdout)["controles"]["cuda_13"])


class TestManifesteQuotas(unittest.TestCase):
    """Les quotas du conteneur (cgroup v2, comme chez Vast et Runpod), pas les cœurs de l'hôte."""

    def lancer(self, cpu_max, memoire, *args):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "cpu.max"), "w").write(cpu_max)
        open(os.path.join(d, "memory.max"), "w").write(memoire)
        return subprocess.run([sys.executable, os.path.join(POD, "manifeste.py"), "--nvidia-smi",
                               os.path.join(ICI, "faux_smi.py"), *args], capture_output=True, text=True,
                              env={**os.environ, "MANIFESTE_CGROUP": d, "FAUX_SMI": "sxm", "CONTAINER_ID": "4242"})

    def test_quota_suffisant(self):
        r = self.lancer("1600000 100000", str(64 * 2**30))
        d = json.loads(r.stdout)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d["vcpu"], 16.0)
        self.assertIn("quota cgroup v2", d["sources"]["vcpu"])
        self.assertIn("limite cgroup", d["sources"]["ram"])
        self.assertEqual((d["loueur"], d["machine"]), ("vast", "4242"))

    def test_quota_trop_petit(self):
        r = self.lancer("800000 100000", str(64 * 2**30))
        self.assertEqual(r.returncode, 1)
        self.assertIn("vcpu_16", r.stderr)

    def test_offre_annoncee_plus_petite(self):
        r = self.lancer("1600000 100000", str(64 * 2**30), "--vcpu-annonces", "12")
        self.assertEqual(r.returncode, 1)
        self.assertIn("offre louée", json.loads(r.stdout)["sources"]["vcpu"])


class TestCopie(unittest.TestCase):
    def tour_borne(self, src, dst, plafond, debit=1_000_000, duree=3):
        subprocess.run([sys.executable, os.path.join(POD, "copier.py"), "--local", "--source", src, "--dest", os.path.join(dst, "seance"),
                        "--tours", "1", "--rapide", "--compteur", os.path.join(dst, "trafic.json"), "--plafond-octets", str(plafond),
                        "--debit", str(debit), "--duree-max", str(duree), "--prioritaires", "a-copier.txt"],
                       capture_output=True, text=True, timeout=120)
        return [json.loads(l) for l in open(os.path.join(dst, "seance-copies.jsonl"))][-1]

    def taille(self, r):
        return sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(r) for f in fs)

    def test_un_fichier_qui_grossit_ne_depasse_jamais_la_reserve(self):
        # cinquième relecture de Sol : chaque tentative est bornée (débit B, durée T imposée) et B × T est réservé AVANT ;
        # un fichier qui grossit à 40 Mo/s pendant l'envoi n'y change rien : les octets arrivés ≤ le compteur réservé
        src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
        open(os.path.join(src, "a-copier.txt"), "w").write("")
        open(os.path.join(src, "journal.jsonl"), "w").write("x" * 1000)
        arret = threading.Event()

        def grossir():
            with open(os.path.join(src, "journal.jsonl"), "ab") as f:
                while not arret.is_set():
                    f.write(b"y" * 4_000_000)
                    f.flush()
                    time.sleep(0.1)
        w = threading.Thread(target=grossir)
        w.start()
        try:
            c = self.tour_borne(src, dst, 10 ** 12)
        finally:
            arret.set()
            w.join()
        reserve = json.load(open(os.path.join(dst, "trafic.json")))["octets"]
        arrive = self.taille(os.path.join(dst, "seance"))
        self.assertEqual(reserve, sum(x["reserve"] for x in c["tentatives"]))
        self.assertTrue(all(x["reserve"] == 1_000_000 * x["T"] for x in c["tentatives"]))
        self.assertGreater(arrive, 1_000_000)                                   # la copie a bien eu lieu…
        self.assertLessEqual(arrive, reserve)                                   # … jamais plus que le réservé
        self.assertLess(arrive, os.path.getsize(os.path.join(src, "journal.jsonl")))   # la source a grossi bien au-delà

    def test_lourds_figes_et_saturation(self):
        # les artefacts lourds ne partent que depuis le dossier d'envoi figé ; au-delà du plafond (l'archive réservée), rien
        src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
        os.makedirs(os.path.join(src, "envoi", "nsys"))
        os.makedirs(os.path.join(src, "nsys"))
        open(os.path.join(src, "nsys", "capture-1.nsys-rep"), "w").write("y" * 5000)
        open(os.path.join(src, "envoi", "nsys", "capture-1.nsys-rep"), "w").write("y" * 5000)
        open(os.path.join(src, "a-copier.txt"), "w").write("envoi/nsys/capture-1.nsys-rep\n")
        open(os.path.join(src, "seance.log"), "w").write("x" * 1000)
        c = self.tour_borne(src, dst, 10 ** 9, debit=100_000)
        self.assertFalse(c.get("sature"))
        self.assertEqual([x["nom"] for x in c["tentatives"]], ["envoi figé", "reste"])
        self.assertTrue(os.path.exists(os.path.join(dst, "seance", "envoi", "nsys", "capture-1.nsys-rep")))
        self.assertFalse(os.path.exists(os.path.join(dst, "seance", "nsys", "capture-1.nsys-rep")))   # l'original vivant : non
        avant = json.load(open(os.path.join(dst, "trafic.json")))["octets"]
        c = self.tour_borne(src, dst, avant + 1000, debit=100_000)              # le reste ne tient plus une tentative
        self.assertTrue(c["sature"])
        self.assertEqual(json.load(open(os.path.join(dst, "trafic.json")))["octets"], avant)   # rien de réservé, rien d'envoyé

    def test_archive_interrompue_puis_relancee_debitee_deux_fois(self):
        # sixième relecture de Sol : la récupération copie l'archive par tentatives bornées, le même compteur persistant ;
        # une tentative interrompue (T trop court) puis relancée : le compteur est débité deux fois, l'archive finit entière
        src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
        arc = os.path.join(src, "seance-finale.tar.zst")
        open(arc, "wb").write(os.urandom(3_000_000))
        cpt, dest = os.path.join(dst, "x-trafic.json"), os.path.join(dst, "archive.tar.zst")
        json.dump({"octets": 1000}, open(cpt, "w"))                     # ce que la séance a déjà compté
        def tentative(duree, plafond=10 ** 9):
            return subprocess.run([sys.executable, os.path.join(POD, "archive_bornee.py"), "--local", "--source", arc, "--dest", dest,
                                   "--compteur", cpt, "--plafond-octets", str(plafond), "--debit", "1000000", "--duree", str(duree)],
                                  capture_output=True, text=True, timeout=60).returncode
        self.assertEqual(tentative(1), 1)                                  # interrompue : 1 Mo/s × 1 s
        partiel = os.path.getsize(dest) if os.path.exists(dest) else 0
        self.assertLess(partiel, 3_000_000)
        self.assertEqual(json.load(open(cpt))["octets"], 1000 + 1_000_000)
        self.assertEqual(tentative(5), 0)                                  # relancée : elle reprend et finit
        self.assertEqual(json.load(open(cpt))["octets"], 1000 + 1_000_000 + 5_000_000)   # débité deux fois
        self.assertEqual(open(dest, "rb").read(), open(arc, "rb").read())
        self.assertEqual(tentative(5, plafond=json.load(open(cpt))["octets"] + 10), 3)    # plus de place : rien ne part
        self.assertEqual(json.load(open(cpt))["octets"], 1000 + 6_000_000)

    def test_limiteur_coupe_au_plafond(self):
        q = subprocess.run([sys.executable, os.path.join(POD, "limiteur.py"), "--plafond", "100000", "--debit", "10000000", "--",
                            "yes", "flot sans fin"], capture_output=True, timeout=30)
        self.assertEqual(q.returncode, 3)
        self.assertEqual(len(q.stdout), 100000)

    def test_rapide_et_file_prioritaire(self):
        # la copie continue de la clôture : la file des artefacts lourds d'abord, les tailles seulement entre deux finales
        src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
        os.makedirs(os.path.join(src, "nsys"))
        open(os.path.join(src, "nsys", "capture-1.nsys-rep"), "w").write("x" * 1000)
        open(os.path.join(src, "a-copier.txt"), "w").write("nsys/capture-1.nsys-rep\n../hors\n")
        dest = os.path.join(dst, "seance")
        p = subprocess.run([sys.executable, os.path.join(POD, "copier.py"), "--local", "--source", src, "--dest", dest, "--tours", "1",
                            "--rapide", "--prioritaires", "a-copier.txt"], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        j = [json.loads(l) for l in open(os.path.join(dst, "seance-copies.jsonl"))]
        self.assertEqual((j[-1]["prioritaires"], j[-1]["mode"], j[-1]["identique"]), (1, "rapide (tailles)", True))
        self.assertTrue(j[-1]["debut"])
        self.assertEqual(open(os.path.join(dest, "nsys", "capture-1.nsys-rep")).read(), "x" * 1000)


    def test_copie_pendant_ecriture_puis_finale_verifiee(self):
        src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
        dest = os.path.join(dst, "seance")
        arret = threading.Event()

        def ecrire():
            with open(os.path.join(src, "journal.jsonl"), "a") as f:
                while not arret.is_set():
                    f.write('{"type":"sonde","t":1}\n')
                    f.flush()
                    time.sleep(0.01)

        open(os.path.join(src, "manifeste.json"), "w").write("{}")
        w = threading.Thread(target=ecrire)
        w.start()
        p = subprocess.run([sys.executable, os.path.join(POD, "copier.py"), "--local", "--source", src, "--dest", dest,
                            "--periode", "1", "--tours", "2"], capture_output=True, text=True, timeout=60)
        self.assertIn("copie :", p.stdout)
        arret.set()
        w.join()
        p = subprocess.run([sys.executable, os.path.join(POD, "copier.py"), "--local", "--source", src, "--dest", dest,
                            "--final"], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("COPIE VÉRIFIÉE", p.stdout)
        self.assertEqual(open(os.path.join(src, "journal.jsonl")).read(), open(os.path.join(dest, "journal.jsonl")).read())

    def test_corruption_detectee(self):
        src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
        dest = os.path.join(dst, "seance")
        open(os.path.join(src, "a.txt"), "w").write("bonjour")
        subprocess.run([sys.executable, os.path.join(POD, "copier.py"), "--local", "--source", src, "--dest", dest,
                        "--tours", "1"], capture_output=True, text=True, timeout=60)
        sys.path.insert(0, POD)
        import copier
        open(os.path.join(dest, "a.txt"), "w").write("bonjouR")
        c = copier.comparer(copier.empreintes_locales(src), copier.empreintes_locales(dest))
        self.assertEqual(c["differents"], ["a.txt"])
        self.assertFalse(c["identique"])

    def test_refus_du_bureau(self):
        p = subprocess.run([sys.executable, os.path.join(POD, "copier.py"), "--local", "--source", "/tmp",
                            "--dest", os.path.expanduser("~/Desktop/interdit"), "--tours", "1"], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Bureau", p.stderr)


if __name__ == "__main__":
    unittest.main()
