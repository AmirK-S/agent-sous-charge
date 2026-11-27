"""Lecture des clés et destruction de la machine côté Mac, à sec (fausses configurations, fausses API).

Écrit après le défaut trouvé par l'orchestrateur le 08/11 : `pod/essai-h100-mac.sh` cherchait `apikey = …` alors que
`~/.runpod/config.toml` est de la forme `[default]` puis `api_key = …` ; la clé lue était vide et la machine n'aurait
pas été supprimée. Ces tests échouent sur l'ancien code.

  python3 -m unittest charge.tests.test_cles -v
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, DEPOT)
from charge import cles  # noqa: E402

FAUSSE = "cle-de-test-0123456789"


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w") as f:
        f.write(texte)


class TestLecture(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_runpod_forme_reelle(self):
        ecrire(f"{self.d}/r.toml", f'[default]\napi_key = "{FAUSSE}"\n')
        self.assertEqual(cles.cle_runpod(f"{self.d}/r.toml"), FAUSSE)

    def test_runpod_autres_formes(self):
        ecrire(f"{self.d}/a.toml", f'apikey = "{FAUSSE}"\n')
        self.assertEqual(cles.cle_runpod(f"{self.d}/a.toml"), FAUSSE)
        ecrire(f"{self.d}/b.toml", f'[default]\napikey = "{FAUSSE}"\n')
        self.assertEqual(cles.cle_runpod(f"{self.d}/b.toml"), FAUSSE)

    def test_runpod_absente_ou_vide(self):
        ecrire(f"{self.d}/v.toml", '[default]\napi_key = ""\n')
        with self.assertRaises(cles.CleAbsente) as e:
            cles.cle_runpod(f"{self.d}/v.toml")
        self.assertNotIn(FAUSSE, str(e.exception))
        with self.assertRaises(cles.CleAbsente):
            cles.cle_runpod(f"{self.d}/inexistant.toml")

    def test_ancienne_expression_ne_lisait_rien(self):
        """Le défaut lui-même : la commande sed de l'ancien script rend une clé vide sur la forme réelle."""
        ecrire(f"{self.d}/r.toml", f'[default]\napi_key = "{FAUSSE}"\n')
        ancien = subprocess.run(["sed", "-n", r's/^apikey *= *"\{0,1\}\([^"]*\)"\{0,1\}/\1/p', f"{self.d}/r.toml"],
                                capture_output=True, text=True).stdout.strip()
        self.assertEqual(ancien, "")

    def test_vast(self):
        ecrire(f"{self.d}/k", FAUSSE + "\n")
        self.assertEqual(cles.cle_vast(f"{self.d}/k"), FAUSSE)
        ecrire(f"{self.d}/vide", "  \n")
        with self.assertRaises(cles.CleAbsente):
            cles.cle_vast(f"{self.d}/vide")

    def test_openrouter_formes(self):
        ancienne = os.environ.pop("OPENROUTER_API_KEY", None)
        try:
            for texte in (f"OPENROUTER_API_KEY={FAUSSE}\n", f"export OPENROUTER_API_KEY='{FAUSSE}'\n",
                          f'# commentaire\nOPENROUTER_API_KEY = "{FAUSSE}"\n'):
                ecrire(f"{self.d}/env", texte)
                self.assertEqual(cles.cle_openrouter(f"{self.d}/env"), FAUSSE, texte)
            ecrire(f"{self.d}/env", "# OPENROUTER_API_KEY=commentee\nOPENROUTER_API_KEY=\n")
            with self.assertRaises(cles.CleAbsente):
                cles.cle_openrouter(f"{self.d}/env")
        finally:
            if ancienne is not None:
                os.environ["OPENROUTER_API_KEY"] = ancienne


class FausseApi:
    """Imite Runpod (DELETE puis GET /pods/{id} → 404) et Vast (DELETE /instances/{id}, GET /instances/)."""

    def __init__(self, vast_garde=False, vast_apres="vide", vast_liste_garde=False, vast_refuse_delete=False):
        self.requetes = []
        self.detruits = set()
        etat = self

        class H(http.server.BaseHTTPRequestHandler):
            def repondre(self, code, corps):
                b = json.dumps(corps).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b)

            def do_DELETE(self):
                etat.requetes.append(("DELETE", self.path, self.headers.get("Authorization")))
                if vast_refuse_delete:  # déjà détruite par la minuterie
                    etat.detruits.add(self.path.rstrip("/").split("/")[-1])
                    return self.repondre(200, {"success": False, "msg": "no such instance"})
                etat.detruits.add(self.path.rstrip("/").split("/")[-1])
                self.repondre(200, {"success": True, "msg": "Instance destroyed successfully"} if "/instances/" in self.path else {})

            def do_GET(self):
                etat.requetes.append(("GET", self.path, self.headers.get("Authorization")))
                if self.path == "/api/v1/instances/":  # la liste v1 (09/11)
                    ids = [] if ("4242" in etat.detruits and not vast_garde and not vast_liste_garde) else [4242]
                    return self.repondre(200, {"success": True, "instances": [{"id": i} for i in ids]})
                if self.path.endswith("/instances/"):  # la liste v0 répond 410 depuis le 09/11
                    return self.repondre(410, {"success": False, "error": "deprecated_endpoint"})
                if "/instances/" in self.path:  # l'instance elle-même : pleine, puis vide, 404 ou 410
                    ident = self.path.rstrip("/").split("/")[-1]
                    if ident in etat.detruits and not vast_garde:
                        if vast_apres in ("404", "410"):
                            return self.repondre(int(vast_apres), {"success": False})
                        return self.repondre(200, {"instances": None})
                    return self.repondre(200, {"instances": {"id": int(ident), "actual_status": "running"}})
                self.repondre(404 if self.path.split("/")[-1] in etat.detruits else 200, {})

            def log_message(self, *a):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()


def detruire(maison, loueur, api, ident="4242"):
    """Lance `essai-h100-mac.sh --detruire-seulement` avec un HOME de test (fausses clés) et une fausse API."""
    dest = os.path.join(maison, "seances")
    os.makedirs(dest, exist_ok=True)
    ecrire(os.path.join(dest, "test-copie-verifiee.json"), "{}")
    env = {**os.environ, "HOME": maison, "DEST": dest, "ATTENTE_VERIF_S": "0",
           "VAST_API": api.url + "/api/v0", "RUNPOD_REST": api.url + "/v1"}
    env.pop("OPENROUTER_API_KEY", None)
    return subprocess.run(["bash", os.path.join(DEPOT, "pod", "essai-h100-mac.sh"), "--loueur", loueur, "--id", ident,
                           "--nom", "test", "--detruire-seulement"], env=env, capture_output=True, text=True, timeout=60)


class TestDestructionMac(unittest.TestCase):
    def setUp(self):
        self.maison = tempfile.mkdtemp()

    def test_runpod_lit_api_key_de_default(self):
        ecrire(f"{self.maison}/.runpod/config.toml", f'[default]\napi_key = "{FAUSSE}"\n')
        api = FausseApi()
        r = detruire(self.maison, "runpod", api)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(("DELETE", "/v1/pods/4242", f"Bearer {FAUSSE}"), api.requetes)
        self.assertIn("n'existe plus (404)", r.stdout)
        self.assertNotIn(FAUSSE, r.stdout + r.stderr)

    def test_vast(self):
        ecrire(f"{self.maison}/.config/vastai/vast_api_key", FAUSSE)
        api = FausseApi()
        r = detruire(self.maison, "vast", api)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(("DELETE", "/api/v0/instances/4242", f"Bearer {FAUSSE}"), api.requetes)
        self.assertIn("n'existe plus (", r.stdout)
        self.assertNotIn("/api/v0/instances/", [q[1] for q in api.requetes if q[0] == "GET"])  # jamais la liste (410)

    def test_vast_instance_404_ou_410_apres_destruction(self):
        ecrire(f"{self.maison}/.config/vastai/vast_api_key", FAUSSE)
        for apres in ("404", "410"):
            api = FausseApi(vast_apres=apres)
            r = detruire(self.maison, "vast", api)
            self.assertEqual(r.returncode, 0, f"{apres} : {r.stdout}")
            self.assertIn("n'existe plus (", r.stdout)

    def test_cle_absente_alerte_sans_rien_envoyer(self):
        ecrire(f"{self.maison}/.runpod/config.toml", '[default]\napi_key = ""\n')
        api = FausseApi()
        r = detruire(self.maison, "runpod", api)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout)
        self.assertEqual(api.requetes, [])

    def test_instance_toujours_listee_alerte(self):
        ecrire(f"{self.maison}/.config/vastai/vast_api_key", FAUSSE)
        api = FausseApi(vast_garde=True)
        r = detruire(self.maison, "vast", api)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout)
        self.assertIn("presente", r.stdout)

    def test_sans_copie_verifiee_pas_de_destruction(self):
        ecrire(f"{self.maison}/.runpod/config.toml", f'[default]\napi_key = "{FAUSSE}"\n')
        api = FausseApi()
        env = {**os.environ, "HOME": self.maison, "DEST": f"{self.maison}/vide", "RUNPOD_REST": api.url + "/v1"}
        r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "essai-h100-mac.sh"), "--loueur", "runpod", "--id", "4242",
                            "--nom", "test", "--detruire-seulement"], env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout)
        self.assertEqual([q for q in api.requetes if q[0] == "DELETE"], [])


class TestDestructionMacListeV1(unittest.TestCase):
    def setUp(self):
        self.maison = tempfile.mkdtemp()
        ecrire(f"{self.maison}/.config/vastai/vast_api_key", FAUSSE)

    def test_liste_v1_qui_garde_l_instance_alerte(self):
        r = detruire(self.maison, "vast", FausseApi(vast_liste_garde=True))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout)
        self.assertIn("encore dans la liste v1", r.stdout)

    def test_deja_detruite_par_la_minuterie(self):
        """Vast ne confirme pas la destruction (la machine n'existe déjà plus) : la vérification conclut quand même."""
        r = detruire(self.maison, "vast", FausseApi(vast_refuse_delete=True))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("n'a pas confirmé", r.stdout)
        self.assertIn("liste v1 : absente", r.stdout)


class TestLancement(unittest.TestCase):
    """09/11 : « cd $W && ( … ) > log … & » gardait la sortie de SSH jusqu'à la fin du script, et « setsid … || nohup … »
    le relançait une seconde fois s'il finissait en erreur."""

    def test_rend_la_main_aussitot_et_lance_une_seule_fois(self):
        w = tempfile.mkdtemp()
        os.makedirs(f"{w}/agent-sous-charge/pod")
        ecrire(f"{w}/agent-sous-charge/pod/essai-h100.sh", 'echo passage >> "$W_TEST/passages"; sleep 5; exit 3\n')
        cmd = subprocess.run(["bash", os.path.join(DEPOT, "pod", "essai-h100-mac.sh"), "--imprimer-lancement", "--a-sec", w,
                              "--nom", "t"], capture_output=True, text=True, env={**os.environ, "DEST": f"{w}/d"}).stdout.strip()
        import time
        t = time.time()
        # comme sshd : bash -c avec des tuyaux en sortie ; communicate() attend que plus personne ne les tienne
        p = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "W_TEST": w})
        sortie, _ = p.communicate(timeout=30)
        self.assertLess(time.time() - t, 3, "la commande de lancement garde la sortie jusqu'à la fin du script")
        self.assertIn("lancé", sortie.decode())
        time.sleep(7)
        self.assertEqual(open(f"{w}/passages").read().count("passage"), 1)

    def test_ancienne_commande_gardait_la_sortie(self):
        """Le défaut lui-même, reproduit : l'ancienne forme bloque jusqu'à la fin du script."""
        w = tempfile.mkdtemp()
        os.makedirs(f"{w}/agent-sous-charge/pod")
        ecrire(f"{w}/agent-sous-charge/pod/essai-h100.sh", "sleep 4\n")
        ancienne = (f"cd {w} && (command -v setsid >/dev/null && setsid nohup bash agent-sous-charge/pod/essai-h100.sh || "
                    f"nohup bash agent-sous-charge/pod/essai-h100.sh) > {w}/seance.log 2>&1 < /dev/null &")
        import time
        t = time.time()
        subprocess.Popen(["bash", "-c", ancienne], stdout=subprocess.PIPE, stderr=subprocess.PIPE).communicate(timeout=30)
        self.assertGreaterEqual(time.time() - t, 3.5)


class TestMinuterieProcessus1(unittest.TestCase):
    def test_identifiants_repris_au_processus_1(self):
        """Minuterie lancée depuis une session SSH sans les variables du loueur : elle les reprend au processus 1."""
        d = tempfile.mkdtemp()
        environ = os.path.join(d, "environ")
        with open(environ, "wb") as f:
            f.write(b"PATH=/usr/bin\0CONTAINER_ID=4242\0CONTAINER_API_KEY=" + FAUSSE.encode() + b"\0")
        api = FausseApi()
        env = {k: v for k, v in os.environ.items() if k not in ("CONTAINER_ID", "CONTAINER_API_KEY", "RUNPOD_POD_ID")}
        env.update({"PROC_ENVIRON": environ, "VAST_API": api.url + "/api/v0", "PERIODE_S": "1", "INACTIVITE_MIN": "0.03",
                    "DELAI_AVANT_SUPPRESSION_S": "0",
                    "DUREE_MAX_MIN": "5", "VLLM_URL": "http://127.0.0.1:9", "FICHIER_ACTIVITE": f"{d}/a",
                    "FICHIER_ETAT": f"{d}/etat"})
        r = subprocess.run(["bash", os.path.join(DEPOT, "charge", "pod", "minuterie.sh")], env=env, capture_output=True,
                           text=True, timeout=30)
        self.assertIn("loueur vast", r.stdout)
        self.assertIn(("DELETE", "/api/v0/instances/4242", f"Bearer {FAUSSE}"), api.requetes)


if __name__ == "__main__":
    unittest.main()
