"""Le suivi côté Mac (pod/essai-h100-mac.sh) et la copie périodique, corrigés après l'essai du 09/11.

  python3 -m unittest charge.tests.test_suivi -v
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
DEPOT = os.path.dirname(os.path.dirname(ICI))
FAUSSE = "cle-vast-de-test-0123456789"


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    open(chemin, "w").write(texte)


class TestLancementSeancePid(unittest.TestCase):
    def test_seance_deja_en_cours_rien_n_est_relance(self):
        w = tempfile.mkdtemp()
        ecrire(f"{w}/agent-sous-charge/pod/essai-h100.sh", 'echo passage >> "$W_TEST/passages"\n')
        dormeur = subprocess.Popen(["sleep", "30"])
        ecrire(f"{w}/seance.pid", str(dormeur.pid))
        try:
            cmd = subprocess.run(["bash", os.path.join(DEPOT, "pod", "essai-h100-mac.sh"), "--imprimer-lancement", "--a-sec", w],
                                 capture_output=True, text=True, env={**os.environ, "DEST": f"{w}/d"}).stdout.strip()
            sortie = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, env={**os.environ, "W_TEST": w}).stdout
            time.sleep(1)
            self.assertIn("déjà-en-cours", sortie)
            self.assertFalse(os.path.exists(f"{w}/passages"))
        finally:
            dormeur.kill()


class TestCopiePeriodique(unittest.TestCase):
    def test_fichier_qui_grossit_n_est_pas_une_erreur(self):
        src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
        arret = threading.Event()

        def ecrire_sans_fin():
            with open(os.path.join(src, "journal.jsonl"), "a") as f:
                while not arret.is_set():
                    f.write('{"type":"sonde"}\n' * 200); f.flush(); time.sleep(0.002)

        w = threading.Thread(target=ecrire_sans_fin); w.start()
        try:
            r = subprocess.run([sys.executable, os.path.join(DEPOT, "charge", "pod", "copier.py"), "--local", "--source", src,
                                "--dest", os.path.join(dst, "s"), "--tours", "1"], capture_output=True, text=True, timeout=60)
        finally:
            arret.set(); w.join()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_vraie_erreur_reste_une_erreur(self):
        dst = tempfile.mkdtemp()
        r = subprocess.run([sys.executable, os.path.join(DEPOT, "charge", "pod", "copier.py"), "--local", "--source",
                            "/chemin/qui/n/existe/pas", "--dest", os.path.join(dst, "s"), "--tours", "1"],
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)


class ApiVastQuiDisparait:
    """L'instance 4242 existe pendant `vivante_s` secondes, puis disparaît (instance null, absente de la liste v1)."""

    def __init__(self, vivante_s):
        self.fin = time.time() + vivante_s
        self.lectures = 0
        etat = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                etat.lectures += 1
                vivante = time.time() < etat.fin
                if self.path == "/api/v1/instances/":
                    corps = {"instances": [{"id": 4242}] if vivante else []}
                else:
                    corps = {"instances": {"id": 4242, "actual_status": "running"} if vivante else None}
                b = json.dumps(corps).encode()
                self.send_response(200); self.end_headers(); self.wfile.write(b)

            def log_message(self, *a):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()


class TestSuiviTolerant(unittest.TestCase):
    def test_ssh_rates_machine_vivante_puis_disparue(self):
        """SSH injoignable : le suivi continue tant que l'API voit la machine, et ne s'arrête que quand elle a disparu."""
        maison = tempfile.mkdtemp()
        ecrire(f"{maison}/.config/vastai/vast_api_key", FAUSSE)
        ecrire(f"{maison}/.config/openrouter/env", "OPENROUTER_API_KEY=cle-de-test\n")
        api = ApiVastQuiDisparait(vivante_s=12)
        env = {**os.environ, "HOME": maison, "DEST": f"{maison}/seances", "VAST_API": api.url + "/api/v0",
               "ECHECS_MAX": "2", "PERIODE_JOURNAL": "1", "DELAI_SSH_JOURNAL": "5"}
        env.pop("OPENROUTER_API_KEY", None)
        r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "essai-h100-mac.sh"), "--loueur", "vast", "--id", "4242",
                            "--hote", "root@127.0.0.1", "--port-ssh", "9", "--nom", "t", "--periode", "600",
                            "--suivre-seulement"], env=env, capture_output=True, text=True, timeout=120)
        self.assertIn("toujours là pour l'API", r.stdout)
        self.assertIn("la machine a disparu", r.stdout)
        self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout)  # message d'alerte habituel, avec la raison
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
