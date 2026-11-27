"""Le routeur (charge/routeur.py), trous comblés le 22/11 (mesures/routeur-local-22-11.md), sans GPU :

- l'attente de la boucle de chaque processus (`--mesures`, « boucle_par_processus » dans /routeur) ;
- l'arrêt réel par `pod/atelier/servir.sh arreter` (même script que sur la machine louée, carte et démon MPS simulés) :
  tous les processus partent, aucun port ne reste pris, aucun orphelin, même avec une réponse en cours ;
- les clients bloqués : une connexion muette, un corps de requête qui n'arrive pas en entier, un client qui ne lit pas,
  un en-tête qui n'arrive pas en entier ; les autres clients sont servis sans retard et les connexions se ferment dans un
  délai borné.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_routeur_22_11
"""
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import psutil

ICI = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VTAU = os.path.expanduser("~/.cache/agent-sous-charge/venv-tau")


def port_libre():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def ports_libres_a_la_suite(n):
    """Un port de base dont les n suivants sont libres aussi (servir.sh arreter vérifie PORT à PORT + 4)."""
    for _ in range(200):
        base = port_libre()
        try:
            for k in range(n):
                s = socket.socket(); s.bind(("127.0.0.1", base + k)); s.close()
            return base
        except OSError:
            continue
    raise AssertionError("pas de ports consécutifs libres")


def attendre(url, s=15):
    fin = time.time() + s
    while time.time() < fin:
        try:
            urllib.request.urlopen(url, timeout=1); return
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    raise AssertionError(f"{url} muet")


def env_depot():
    return dict(os.environ, PYTHONPATH=os.pathsep.join(x for x in (ICI, os.environ.get("PYTHONPATH")) if x))


def lancer_amont(port, morceaux=3, pas_ms=5.0, **kw):
    """L'amont minime du banc (charge.banc_routeur.servir_amont) dans son processus."""
    return subprocess.Popen([sys.executable, "-c", f"from charge.banc_routeur import servir_amont; servir_amont({port}, {morceaux}, {pas_ms}, 5.0)"],
                            cwd=ICI, env=env_depot(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)


def corps(prompt=(1, 2, 3), stream=True):
    return json.dumps({"model": "faux", "prompt": list(prompt), "max_tokens": 4, "stream": stream}).encode()


def requete_complete(port, conv="k", timeout=10):
    r = urllib.request.Request(f"http://127.0.0.1:{port}/v1/completions", corps(),
                               {"Content-Type": "application/json", "X-Conversation": conv})
    t = time.monotonic()
    texte = urllib.request.urlopen(r, timeout=timeout).read().decode()
    return time.monotonic() - t, texte


def lire_routeur(port):
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/routeur", timeout=10))


def arreter_tout(*procs):
    for p in procs:
        if p is None or p.poll() is not None:
            continue
        try:
            fils = psutil.Process(p.pid).children(recursive=True)
        except psutil.Error:
            fils = []
        p.terminate()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait(5)
        for q in fils:
            try:
                q.kill()
            except psutil.Error:
                pass


class TestBoucle(unittest.TestCase):
    """L'attente de la boucle, par processus, sous --mesures seulement."""

    def lancer(self, *args):
        self.amont_port, self.port = port_libre(), port_libre()
        self.amont = lancer_amont(self.amont_port)
        self.routeur = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(self.port), "--amont",
                                         f"http://127.0.0.1:{self.amont_port}", *args], cwd=ICI, env=env_depot(),
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(arreter_tout, self.routeur, self.amont)
        attendre(f"http://127.0.0.1:{self.amont_port}/health")
        attendre(f"http://127.0.0.1:{self.port}/health")

    def test_un_processus_avec_mesures(self):
        self.lancer("--mesures")
        for k in range(5):
            requete_complete(self.port, f"c{k}")
        time.sleep(0.6)
        b = lire_routeur(self.port)["boucle_par_processus"]
        self.assertEqual(len(b), 1)
        (p, v), = b.items()
        self.assertEqual(int(p), self.routeur.pid)
        self.assertGreater(v["reveils"], 5)                       # un réveil toutes les 50 ms
        self.assertEqual(sum(v["tranches"]), v["reveils"])
        self.assertEqual(len(v["tranches"]), 5)
        self.assertGreaterEqual(v["retard_max_ms"], v["retard_moyen_ms"])

    def test_sans_mesures_rien_de_plus(self):
        self.lancer()
        requete_complete(self.port)
        self.assertNotIn("boucle_par_processus", lire_routeur(self.port))

    def test_plusieurs_processus_un_releve_chacun(self):
        self.lancer("--mesures", "--processus", "3")
        for k in range(12):
            requete_complete(self.port, f"c{k}")
        time.sleep(1.6)
        etat = lire_routeur(self.port)
        self.assertEqual(len(etat["boucle_par_processus"]), 3)
        self.assertEqual(set(etat["boucle_par_processus"]), set(etat["requetes_par_processus"]))
        for v in etat["boucle_par_processus"].values():
            self.assertGreater(v["reveils"], 5)

    def test_une_boucle_occupee_se_voit(self):
        # un corps de 3 millions de nombres : json.loads garde la boucle une fraction de seconde, la sonde le voit
        self.lancer("--mesures")
        gros = ("[" + ",".join(["1"] * 3_000_000) + "]").encode()
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/completions", b'{"prompt": ' + gros + b', "stream": true}',
                                   {"Content-Type": "application/json", "X-Conversation": "gros"})
        try:
            urllib.request.urlopen(r, timeout=60).read()
        except urllib.error.URLError:
            pass
        time.sleep(0.3)
        v = next(iter(lire_routeur(self.port)["boucle_par_processus"].values()))
        self.assertGreater(v["retard_max_ms"], 30, v)
        self.assertGreater(sum(v["tranches"][2:]), 0)


class TestArretReel(unittest.TestCase):
    """`bash pod/atelier/servir.sh arreter`, le vrai script, sur un routeur à 3 processus et deux instances (des enfants
    d'un parent, comme sur la machine louée), une réponse en cours. La carte est simulée (CARTE=faux : aucune mémoire)."""

    def test_arret_par_servir_sh(self):
        if not os.path.exists(os.path.join(VTAU, "bin", "python")):
            self.skipTest("pas de venv-tau")
        w = tempfile.mkdtemp(prefix="arret-")
        self.addCleanup(shutil.rmtree, w, True)
        os.makedirs(os.path.join(w, "seance"))
        base = ports_libres_a_la_suite(5)
        dossiers_avant = set(glob.glob("/tmp/routeur-*"))   # avant le lancement : le dossier du routeur doit en disparaître
        # le parent des instances ($W/vllm.pid) : un bash dont les enfants sont les deux amonts (un lent, un rapide)
        a1, a2 = base + 1, base + 2
        parent = subprocess.Popen(["bash", "-c", f"{sys.executable} -c \"from charge.banc_routeur import servir_amont; servir_amont({a1}, 3, 5.0, 5.0)\" & "
                                  f"{sys.executable} -c \"from charge.banc_routeur import servir_amont; servir_amont({a2}, 400, 500.0, 5.0)\" & wait"],
                                  cwd=ICI, env=env_depot(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        routeur = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(base), "--amont",
                                    f"http://127.0.0.1:{a1},http://127.0.0.1:{a2}", "--mesures", "--processus", "3"],
                                   cwd=ICI, env=env_depot(), stdout=subprocess.DEVNULL, stderr=open(os.path.join(w, "routeur.log"), "w"),
                                   start_new_session=True)
        self.addCleanup(arreter_tout, routeur, parent)
        for p in (routeur, parent):   # sur la machine louée, le parent est un sous-shell déjà sorti (init récolte) : ici, récolter
            threading.Thread(target=p.wait, daemon=True).start()
        with open(os.path.join(w, "vllm.pid"), "w") as f:
            f.write(str(parent.pid))
        with open(os.path.join(w, "routeur.pid"), "w") as f:
            f.write(str(routeur.pid))
        for p in (a1, a2):
            attendre(f"http://127.0.0.1:{p}/health")
        attendre(f"http://127.0.0.1:{base}/health")
        from charge.routeur import instance_de
        lent = next(f"c{k}" for k in range(100) if instance_de({"x-conversation": f"c{k}"}, {}, 2) == 1)
        # une réponse en cours (l'amont lent : 400 morceaux espacés de 0,5 s), lue par un client qui reste connecté
        s = socket.create_connection(("127.0.0.1", base), timeout=10)
        c = corps()
        s.sendall(b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nX-Conversation: %b\r\nContent-Length: %d\r\n\r\n%b"
                  % (lent.encode(), len(c), c))
        self.assertIn(b"200", s.recv(4096))
        self.addCleanup(s.close)
        avant = set()
        for r in (routeur, parent):
            avant.add(r.pid)
            avant.update(q.pid for q in psutil.Process(r.pid).children(recursive=True))
        self.assertGreaterEqual(len(avant), 1 + 3 + 1 + 2 - 0, avant)   # superviseur, 3 processus, parent, 2 amonts (et leurs aides)
        env = dict(os.environ, W=w, SEANCE=os.path.join(w, "seance"), VTAU=VTAU, PORT_VLLM=str(base), CARTE="faux",
                   MPS_DIR=os.path.join(w, "mps"), HF_HOME=os.path.join(w, "hf"), PYTHONPATH=ICI)
        t = time.monotonic()
        r = subprocess.run(["bash", os.path.join(ICI, "pod", "atelier", "servir.sh"), "arreter"], env=env, cwd=ICI,
                           capture_output=True, text=True, timeout=200)
        duree = time.monotonic() - t
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertIn("service arrêté", r.stderr)
        vivants = [p for p in avant if psutil.pid_exists(p) and psutil.Process(p).status() != psutil.STATUS_ZOMBIE]
        self.assertEqual(vivants, [], f"orphelins après l'arrêt : {vivants}")
        for p in range(base, base + 5):
            with socket.socket() as t_:
                t_.settimeout(1)
                self.assertNotEqual(t_.connect_ex(("127.0.0.1", p)), 0, f"le port {p} répond encore")
            with socket.socket() as t_:
                t_.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                t_.bind(("127.0.0.1", p))   # lève si le port est encore pris
        self.assertFalse(os.path.exists(os.path.join(w, "vllm.pid")))
        self.assertFalse(os.path.exists(os.path.join(w, "routeur.pid")))
        self.assertEqual(set(glob.glob("/tmp/routeur-*")) - dossiers_avant, set(), "le dossier des prises Unix reste")
        self.assertLess(duree, 90, f"arrêt trop long : {duree:.0f} s")
        print(f"\n[arrêt réel : {duree:.1f} s, {len(avant)} processus, tous partis, ports {base} à {base + 4} libres]", file=sys.stderr)


class TestClientsBloques(unittest.TestCase):
    """Un client bloqué ne gêne ni les autres ni le routeur ; sa connexion se ferme dans un délai borné."""

    @classmethod
    def setUpClass(cls):
        cls.amont_port, cls.port = port_libre(), port_libre()
        cls.compte = os.path.join(tempfile.mkdtemp(), "journal")
        cls.amont = lancer_amont(cls.amont_port)
        cls.routeur = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(cls.port), "--amont",
                                        f"http://127.0.0.1:{cls.amont_port}", "--mesures", "--processus", "2",
                                        "--lecture-s", "2", "--inactif-client-s", "2"], cwd=ICI, env=env_depot(),
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        attendre(f"http://127.0.0.1:{cls.amont_port}/health")
        attendre(f"http://127.0.0.1:{cls.port}/health")

    @classmethod
    def tearDownClass(cls):
        arreter_tout(cls.routeur, cls.amont)

    def ouvrir(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        return s

    def autres_clients_servis(self, n=10, borne_s=1.0):
        """Pendant qu'un client est bloqué : n requêtes complètes, chacune sous `borne_s`."""
        for k in range(n):
            d, texte = requete_complete(self.port, f"autre{k}")
            self.assertIn("[DONE]", texte)
            self.assertLess(d, borne_s)

    def fermee_en(self, s, borne_s):
        """Le temps avant que le routeur ferme la connexion (lecture à 0 octet), ou None au-delà de `borne_s`."""
        s.settimeout(borne_s)
        t = time.monotonic()
        try:
            while True:
                m = s.recv(65536)
                if not m:
                    return time.monotonic() - t
        except socket.timeout:
            return None
        except ConnectionError:
            return time.monotonic() - t

    def requetes_vers_amont(self):
        return sum(lire_routeur(self.port)["requetes"].values())

    def test_connexion_muette_fermee_et_les_autres_servis(self):
        s = self.ouvrir()
        self.autres_clients_servis()
        d = self.fermee_en(s, 8)
        self.assertIsNotNone(d, "la connexion muette n'a pas été fermée en 8 s (délai réglé à 2 s)")
        self.assertLess(d, 6)

    def test_corps_incomplet_408_et_rien_vers_l_amont(self):
        avant = self.requetes_vers_amont()
        s = self.ouvrir()
        s.sendall(b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 1000\r\n\r\n{\"prompt\": [")
        self.autres_clients_servis()
        s.settimeout(8)
        t = time.monotonic()
        reponse = s.recv(4096)
        self.assertTrue(reponse.startswith(b"HTTP/1.1 408"), reponse[:80])
        self.assertLess(time.monotonic() - t, 6)
        self.assertEqual(self.fermee_en(s, 4) is not None, True, "la connexion reste ouverte après le 408")
        lents = lire_routeur(self.port).get("clients_lents", 0)
        self.assertGreaterEqual(lents, 1)
        self.assertEqual(self.requetes_vers_amont() - avant, 10, "seules les 10 requêtes des autres clients sont parties vers l'amont")

    def test_client_qui_ne_lit_pas(self):
        # il envoie une requête complète et ne lit rien : sa réponse tient dans les tampons du noyau, la requête de
        # l'amont se termine, et la connexion est fermée par le délai d'inactivité ; les autres ne sont pas gênés
        s = self.ouvrir()
        c = corps()
        s.sendall(b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nX-Conversation: muet\r\nContent-Length: %d\r\n\r\n%b" % (len(c), c))
        self.autres_clients_servis()
        d = self.fermee_en(s, 10)   # le premier recv rend les données, puis la fermeture
        self.assertIsNotNone(d)

    def test_en_tete_incomplet_ferme_et_les_autres_servis(self):
        # (uvicorn seul n'arme aucun délai pour un en-tête commencé : H11Borne le fait, après --lecture-s)
        s = self.ouvrir()
        s.sendall(b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Le")
        self.autres_clients_servis()
        d = self.fermee_en(s, 8)
        self.assertIsNotNone(d, "l'en-tête inachevé n'a pas fermé la connexion en 8 s (délai réglé à 2 s)")
        self.assertLess(d, 6)
        self.autres_clients_servis(3)

    def test_requete_lente_mais_complete_est_servie(self):
        # des octets qui arrivent au compte-gouttes (0,5 s d'écart, sous le délai de 2 s) ne sont pas coupés
        s = self.ouvrir()
        c = corps()
        brut = b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nX-Conversation: lent\r\nContent-Length: %d\r\n\r\n%b" % (len(c), c)
        for k in range(0, len(brut), len(brut) // 3 + 1):
            s.sendall(brut[k:k + len(brut) // 3 + 1])
            time.sleep(0.5)
        s.settimeout(8)
        recu = b""
        while b"[DONE]" not in recu:
            m = s.recv(65536)
            self.assertTrue(m, "connexion fermée avant la fin")
            recu += m
        self.assertTrue(recu.startswith(b"HTTP/1.1 200"))

    def test_en_tete_au_compte_gouttes_ferme_quand_meme(self):
        # un octet toutes les 0,5 s : chaque octet ne repousse pas l'échéance (2 s depuis le premier)
        s = self.ouvrir()
        t = time.monotonic()
        brut = b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nX-Long: " + b"a" * 200
        ferme = None
        for k in range(len(brut)):
            try:
                s.sendall(brut[k:k + 1])
                s.settimeout(0.5)
                if s.recv(100) == b"":
                    ferme = time.monotonic() - t
                    break
            except socket.timeout:
                pass
            except OSError:
                ferme = time.monotonic() - t
                break
            if time.monotonic() - t > 12:
                break
        self.assertIsNotNone(ferme, "l'en-tête au compte-gouttes tient la connexion ouverte")
        self.assertLess(ferme, 6)

    def test_tokenize_corps_incomplet_408(self):
        s = self.ouvrir()
        s.sendall(b"POST /tokenize HTTP/1.1\r\nHost: x\r\nContent-Length: 500\r\n\r\n{")
        s.settimeout(8)
        self.assertTrue(s.recv(4096).startswith(b"HTTP/1.1 408"))

    def test_beaucoup_de_connexions_muettes(self):
        muettes = []
        for _ in range(100):   # (macOS borne la file d'écoute à 128 : sous charge, au-delà le noyau refuse la connexion)
            muettes.append(self.ouvrir())
        self.autres_clients_servis(10, 1.5)
        for s in muettes:
            self.assertIsNotNone(self.fermee_en(s, 8))


class TestPipelineEtReutilisation(unittest.TestCase):
    """Délai d'inactivité long (30 s) et délai de lecture court (2 s) : l'en-tête d'une requête suivante, venu avec la
    précédente, n'hérite pas du délai long ; une connexion réutilisée sans attente n'est pas coupée."""

    @classmethod
    def setUpClass(cls):
        cls.amont_port, cls.port = port_libre(), port_libre()
        cls.amont = lancer_amont(cls.amont_port)
        cls.routeur = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(cls.port), "--amont",
                                        f"http://127.0.0.1:{cls.amont_port}", "--lecture-s", "2", "--inactif-client-s", "30"],
                                       cwd=ICI, env=env_depot(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        attendre(f"http://127.0.0.1:{cls.amont_port}/health")
        attendre(f"http://127.0.0.1:{cls.port}/health")

    @classmethod
    def tearDownClass(cls):
        arreter_tout(cls.routeur, cls.amont)

    def brut(self, conv):
        c = corps()
        return b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nX-Conversation: %b\r\nContent-Length: %d\r\n\r\n%b" % (conv.encode(), len(c), c)

    def lire_reponse(self, s):
        recu = b""
        while not recu.endswith(b"0\r\n\r\n"):   # la fin du flux en morceaux : la réponse suivante repart d'un octet propre
            m = s.recv(65536)
            self.assertTrue(m, "connexion fermée avant la fin")
            recu += m
        return recu

    def test_connexion_reutilisee(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        for k in range(5):
            s.sendall(self.brut(f"r{k}"))
            self.assertTrue(self.lire_reponse(s).startswith(b"HTTP/1.1 200"))
        time.sleep(3)   # plus que --lecture-s : une connexion au repos entre deux requêtes n'est pas coupée (30 s)
        s.sendall(self.brut("apres"))
        self.assertTrue(self.lire_reponse(s).startswith(b"HTTP/1.1 200"))

    def test_en_tete_suivant_partiel_en_pipeline(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        s.sendall(self.brut("p1") + b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Le")
        self.assertTrue(self.lire_reponse(s).startswith(b"HTTP/1.1 200"))
        t = time.monotonic()
        s.settimeout(10)
        try:
            while s.recv(65536):
                pass
        except ConnectionError:
            pass
        self.assertLess(time.monotonic() - t, 6, "l'en-tête partiel a hérité du délai d'inactivité de 30 s")

    def test_flux_plus_long_que_les_delais(self):
        # une réponse de 4 s (8 morceaux de 0,5 s) avec --lecture-s 2 : aucun délai ne coupe une réponse en cours
        port = port_libre()
        amont = lancer_amont(port, morceaux=8, pas_ms=500.0)
        self.addCleanup(arreter_tout, amont)
        attendre(f"http://127.0.0.1:{port}/health")
        pr = port_libre()
        r = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(pr),
                              "--amont", f"http://127.0.0.1:{port}", "--lecture-s", "2", "--inactif-client-s", "2"],
                             cwd=ICI, env=env_depot(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(arreter_tout, r)
        attendre(f"http://127.0.0.1:{pr}/health")
        d, texte = requete_complete(pr, "long", timeout=20)
        self.assertIn("[DONE]", texte)
        self.assertGreater(d, 3.5)


if __name__ == "__main__":
    unittest.main()
