"""Journal en continu, garde-fou du suivi et minuterie qui attend la copie (après le repérage du 09/11).

  python3 -m unittest charge.tests.test_continu -v
"""
import http.server
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
POD = os.path.join(DEPOT, "pod")


class Ecrivain(threading.Thread):
    """Ajoute une ligne au journal toutes les 20 ms, comme le générateur."""

    def __init__(self, chemin):
        super().__init__(daemon=True)
        self.chemin, self.arret, self.n = chemin, threading.Event(), 0

    def run(self):
        os.makedirs(os.path.dirname(self.chemin), exist_ok=True)
        with open(self.chemin, "a") as f:
            while not self.arret.is_set():
                f.write(f'{{"type":"tour","n":{self.n},"t":{time.time():.3f}}}\n'); f.flush()
                self.n += 1
                time.sleep(0.02)


def flux(w, fin, local, coupure=None):
    env = {**os.environ, "FLUX_W": w, "FLUX_FIN": fin, "FLUX_A_SEC": "1"}
    if coupure:
        env["COUPURE"] = coupure
    return subprocess.Popen(["bash", os.path.join(POD, "flux-continu.sh"), "seance/escalier/journal.jsonl", local], env=env)


class TestFluxContinu(unittest.TestCase):
    def test_machine_qui_disparait_n_emporte_rien_de_plus_que_quelques_secondes(self):
        d = tempfile.mkdtemp(); w = os.path.join(d, "machine"); fin = os.path.join(d, "termine"); local = os.path.join(d, "mac.jsonl")
        source = os.path.join(w, "seance", "escalier", "journal.jsonl")
        e = Ecrivain(source); e.start()
        p = flux(w, fin, local)
        time.sleep(4)
        e.arret.set(); e.join()
        instantane = open(source).read()          # ce que la machine avait juste avant de disparaître
        time.sleep(3)
        shutil.rmtree(w)                          # la machine disparaît
        time.sleep(2)
        open(fin, "w").close(); p.wait(timeout=20)
        recu = open(local).read()
        self.assertEqual(recu, instantane)        # rien de perdu, rien de doublé

    def test_coupure_puis_reprise_a_l_octet_pres(self):
        d = tempfile.mkdtemp(); w = os.path.join(d, "machine"); fin = os.path.join(d, "termine"); local = os.path.join(d, "mac.jsonl")
        coupure = os.path.join(d, "coupure")
        source = os.path.join(w, "seance", "escalier", "journal.jsonl")
        e = Ecrivain(source); e.start()
        p = flux(w, fin, local, coupure)
        time.sleep(2)
        open(coupure, "w").close()                # coupure SSH simulée
        time.sleep(6)
        pendant = os.path.getsize(local)
        self.assertLess(pendant, os.path.getsize(source))   # le Mac ne reçoit plus rien pendant la coupure
        os.remove(coupure)
        time.sleep(9)                             # reconnexion (5 s) et rattrapage
        e.arret.set(); e.join(); time.sleep(3)
        open(fin, "w").close(); p.wait(timeout=20)
        self.assertEqual(open(local).read(), open(source).read())
        lignes = open(local).read().splitlines()
        self.assertEqual([int(l.split('"n":')[1].split(",")[0]) for l in lignes], list(range(len(lignes))))


class TestGardeFou(unittest.TestCase):
    def preparer(self, age_s):
        d = tempfile.mkdtemp(); dest = os.path.join(d, "seance")
        open(dest + ".battement", "w").write(str(int(time.time()) - age_s))
        open(dest + ".args", "w").write("--loueur vast --id 4242 --nom test ")
        return d, dest

    def lancer(self, dest, suivi, commande):
        env = {**os.environ, "GARDE_DELAI_S": "5", "GARDE_PAS_S": "1", "GARDE_COMMANDE": commande}
        return subprocess.Popen(["bash", os.path.join(POD, "garde-mac.sh"), dest, str(suivi)], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def test_suivi_fige_releve(self):
        d, dest = self.preparer(age_s=600)
        suivi = subprocess.Popen(["sleep", "300"])
        sortie = os.path.join(d, "relais.txt")
        g = self.lancer(dest, suivi.pid, f"echo >> {sortie}")
        g.wait(timeout=30)
        suivi.wait(timeout=10)                       # le suivi figé a été arrêté
        self.assertIn("--suivre-seulement", open(sortie).read())
        self.assertIn("--loueur vast --id 4242", open(sortie).read())
        self.assertIn("ne progresse plus", open(dest + ".log").read())

    def test_battement_vide_ou_illisible_ne_declenche_jamais(self):
        """11/11 : un battement lu vide (écriture en cours) ou illisible est noté, jamais pris pour un suivi figé."""
        for valeur in ("", "abc", "12 34\n"):
            d, dest = self.preparer(age_s=0)
            open(dest + ".battement", "w").write(valeur)        # date du fichier : maintenant
            suivi = subprocess.Popen(["sleep", "300"])
            g = self.lancer(dest, suivi.pid, "echo relais")
            def garder_frais():
                for _ in range(8):
                    os.utime(dest + ".battement"); time.sleep(1)  # le fichier reste récent, sa valeur illisible
                open(dest + ".termine", "w").close()
            threading.Thread(target=garder_frais).start()
            g.wait(timeout=30)
            self.assertIsNone(suivi.poll(), valeur)             # jamais arrêté
            suivi.kill()
            self.assertNotIn("relais", g.stdout.read(), valeur)
            self.assertIn("battement illisible", open(dest + ".log").read(), valeur)
            self.assertNotIn("ne progresse plus", open(dest + ".log").read(), valeur)

    def test_battement_ecrit_d_un_coup(self):
        """La fonction battre d'essai-h100-mac.sh écrit à côté puis renomme : jamais de fichier vide à lire."""
        s = open(os.path.join(POD, "essai-h100-mac.sh")).read()
        ligne = next(l for l in s.splitlines() if l.startswith("battre() {"))
        self.assertIn("mv -f", ligne)
        d = tempfile.mkdtemp(); b = os.path.join(d, "x.battement")
        script = f'BATTEMENT="{b}"\n{ligne}\nfor i in $(seq 300); do battre; done'
        p = subprocess.Popen(["bash", "-c", script])
        vides = 0
        while p.poll() is None:
            try:
                v = open(b).read()
                vides += v.strip() == ""
            except FileNotFoundError:
                pass
        self.assertEqual(vides, 0)

    def test_suivi_vivant_et_qui_bat_laisse_tranquille(self):
        d, dest = self.preparer(age_s=0)
        suivi = subprocess.Popen(["sleep", "300"])
        g = self.lancer(dest, suivi.pid, "echo relais")
        def battre():
            for _ in range(8):
                open(dest + ".battement", "w").write(str(int(time.time()))); time.sleep(1)
            open(dest + ".termine", "w").close()
        threading.Thread(target=battre).start()
        g.wait(timeout=30)
        self.assertIsNone(suivi.poll())              # jamais arrêté
        suivi.kill()
        self.assertNotIn("relais", g.stdout.read())


class Metriques:
    def __init__(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.end_headers(); self.wfile.write(b'vllm:request_success_total{a="0"} 0\n')

            def log_message(self, *a):
                pass
        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.s.server_address[1]}"
        threading.Thread(target=self.s.serve_forever, daemon=True).start()


class TestMinuterieAttendLaCopie(unittest.TestCase):
    def minuterie(self, d, **env):
        m = Metriques()
        e = {**os.environ, "SIMULATION": "1", "PERIODE_S": "1", "VLLM_URL": m.url, "DUREE_MAX_MIN": "0.05",
             "INACTIVITE_MIN": "10", "FICHIER_ACTIVITE": f"{d}/activite", "FICHIER_ETAT": f"{d}/etat",
             "FICHIER_SIMULATION": f"{d}/supprime", "FICHIER_FIN": f"{d}/FIN", "FICHIER_COPIE_OK": f"{d}/COPIE_OK",
             "FICHIER_PID_SEANCE": f"{d}/seance.pid", **env}
        return subprocess.Popen(["bash", os.path.join(DEPOT, "charge", "pod", "minuterie.sh")], env=e,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def test_duree_max_arrete_la_seance_ecrit_fin_et_attend_la_copie(self):
        d = tempfile.mkdtemp()
        seance = subprocess.Popen(["sleep", "300"])
        open(f"{d}/seance.pid", "w").write(str(seance.pid))
        p = self.minuterie(d, ATTENTE_COPIE_MAX_S="60")
        t = time.time()
        while not os.path.exists(f"{d}/FIN") and time.time() - t < 30:
            time.sleep(0.2)
        self.assertTrue(os.path.exists(f"{d}/FIN"))
        self.assertIsNotNone(seance.poll())                  # la séance a été arrêtée avant FIN
        time.sleep(3)
        self.assertFalse(os.path.exists(f"{d}/supprime"))   # elle attend la copie
        open(f"{d}/COPIE_OK", "w").close()
        sortie, _ = p.communicate(timeout=30)
        self.assertTrue(os.path.exists(f"{d}/supprime"))
        self.assertIn("copie finale confirmée", sortie)

    def test_sans_copie_la_machine_est_arretee_pas_detruite(self):
        d = tempfile.mkdtemp()
        p = self.minuterie(d, ATTENTE_COPIE_MAX_S="4", FICHIER_RAISON=f"{d}/raison")
        sortie, _ = p.communicate(timeout=40)
        self.assertTrue(os.path.exists(f"{d}/FIN"))
        self.assertTrue(open(f"{d}/supprime").read().startswith("arret"))   # simulé : arrêt, pas destruction
        self.assertIn("ARRÊT de la machine", sortie)
        self.assertIn("disque gardé", open(f"{d}/raison").read())


class FausseVast:
    """PUT /api/v0/instances/{id} (arrêt, démarrage), GET /api/v0/instances/{id}/ et la liste v1."""

    def __init__(self, etat="running", avec_ports=True):
        self.requetes, self.etat = [], etat
        moi = self

        class H(http.server.BaseHTTPRequestHandler):
            def rep(self, code, corps):
                import json
                b = json.dumps(corps).encode(); self.send_response(code); self.end_headers(); self.wfile.write(b)

            def do_PUT(self):
                import json
                n = int(self.headers.get("Content-Length") or 0); c = json.loads(self.rfile.read(n) or b"{}")
                moi.requetes.append(("PUT", self.path, self.headers.get("Authorization"), c))
                moi.etat = c.get("state", moi.etat)
                self.rep(200, {"success": True})

            def do_GET(self):
                moi.requetes.append(("GET", self.path, self.headers.get("Authorization"), None))
                if self.path == "/api/v1/instances/":
                    return self.rep(200, {"instances": [] if moi.etat == "absente" else [{"id": 4242}]})
                if moi.etat == "absente":
                    return self.rep(200, {"instances": None})
                i = {"id": 4242, "intended_status": moi.etat, "actual_status": "running" if moi.etat == "running" else "exited",
                     "storage_cost": 0.1333, "disk_space": 180}
                if moi.etat == "running" and avec_ports:
                    i.update({"public_ipaddr": "203.0.113.5", "ports": {"22/tcp": [{"HostPort": "41234"}]}})
                self.rep(200, {"instances": i})

            def log_message(self, *a):
                pass
        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.s.server_address[1]}/api/v0"
        threading.Thread(target=self.s.serve_forever, daemon=True).start()


class TestArretReel(unittest.TestCase):
    def test_minuterie_arrete_vast_avec_la_cle_de_l_instance(self):
        d = tempfile.mkdtemp(); api = FausseVast()
        m = Metriques()
        e = {**os.environ, "SIMULATION": "0", "PERIODE_S": "1", "VLLM_URL": m.url, "DUREE_MAX_MIN": "0.05", "INACTIVITE_MIN": "10",
             "FICHIER_ACTIVITE": f"{d}/a", "FICHIER_ETAT": f"{d}/etat", "FICHIER_FIN": f"{d}/FIN", "FICHIER_COPIE_OK": f"{d}/COPIE_OK",
             "ATTENTE_COPIE_MAX_S": "2", "CONTAINER_ID": "4242", "CONTAINER_API_KEY": "cle-instance", "VAST_API": api.url}
        r = subprocess.run(["bash", os.path.join(DEPOT, "charge", "pod", "minuterie.sh")], env=e, capture_output=True, text=True, timeout=40)
        self.assertIn(("PUT", "/api/v0/instances/4242", "Bearer cle-instance", {"state": "stopped"}), api.requetes)
        self.assertFalse([q for q in api.requetes if q[0] == "DELETE"])
        self.assertIn("arrêtée par l'API de Vast", r.stdout)


class TestLoueurOutils(unittest.TestCase):
    def etat(self, api, maison):
        os.makedirs(f"{maison}/.config/vastai", exist_ok=True)
        open(f"{maison}/.config/vastai/vast_api_key", "w").write("cle-test")
        r = subprocess.run(["python3", os.path.join(POD, "loueur_outils.py"), "etat", "vast", "4242"], capture_output=True, text=True,
                           env={**os.environ, "HOME": maison, "VAST_API": api.url}, timeout=30)
        import json
        return json.loads(r.stdout)

    def test_etats(self):
        maison = tempfile.mkdtemp()
        api = FausseVast("running")
        e = self.etat(api, maison)
        self.assertEqual((e["etat"], e["hote"], e["port"]), ("marche", "203.0.113.5", 41234))
        self.assertAlmostEqual(e["stockage_dollars_par_heure"], 0.1333 * 180 / 720, places=3)
        api.etat = "stopped"
        self.assertEqual(self.etat(api, maison)["etat"], "arretee")
        api.etat = "absente"
        self.assertEqual(self.etat(api, maison)["etat"], "absente")
        subprocess.run(["python3", os.path.join(POD, "loueur_outils.py"), "demarrer", "vast", "4242"], capture_output=True,
                       env={**os.environ, "HOME": maison, "VAST_API": api.url}, timeout=30)
        self.assertEqual(api.requetes[-1][3], {"state": "running"})


class TestPlafond48h(unittest.TestCase):
    def test_arretee_depuis_plus_de_48h_detruite_sans_copie(self):
        d = tempfile.mkdtemp(); w = os.path.join(d, "machine"); dest_base = os.path.join(d, "mac")
        os.makedirs(os.path.join(w, "seance"))
        open(os.path.join(w, "seance", "minuterie-suppression"), "w").write("arret : durée maximale\n")
        os.makedirs(dest_base)
        open(os.path.join(dest_base, "t.lance"), "w").write(str(int(time.time()) - 3 * 24 * 3600))
        env = {**os.environ, "DEST": dest_base, "ECHECS_MAX": "1", "PERIODE_JOURNAL": "1", "GARDE_NIVEAU": "9", "GARDE_RELAIS": "1"}
        r = subprocess.run(["bash", os.path.join(POD, "essai-h100-mac.sh"), "--a-sec", w, "--nom", "t", "--periode", "600",
                            "--suivre-seulement"], env=env, capture_output=True, text=True, timeout=120)
        self.assertIn("arrêtée depuis plus de 48 h", r.stdout)
        self.assertIn("DESTRUCTION SANS COPIE", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(dest_base, "t.detruite")))


if __name__ == "__main__":
    unittest.main()
