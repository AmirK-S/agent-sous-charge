"""pod/louer-runpod.sh à sec, contre une fausse API de Runpod (aucune location réelle).

  python3 -m unittest charge.tests.test_louer_runpod -v
"""
import http.server
import json
import os
import subprocess
import tempfile
import threading
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
DIGEST = "sha256:d7290778afda0c698ce131c7a7d0505fa2043ee03890fb3855dc4f93a90a40d5"
FAUSSE = "cle-runpod-de-test-0123456789"


class FausseRunpod:
    def __init__(self, prix={"COMMUNITY": None, "SECURE": 3.99}, refus=(), pret=True, garde=False):
        self.requetes, self.pods = [], {}
        etat = self

        class H(http.server.BaseHTTPRequestHandler):
            def rep(self, code, corps):
                b = json.dumps(corps).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b)

            def corps(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}")

            def do_POST(self):
                c = self.corps()
                etat.requetes.append(("POST", self.path, self.headers.get("Authorization"), c))
                if self.path == "/graphql":
                    nuage = "COMMUNITY" if "secureCloud: false" in c["query"] else "SECURE"
                    p = prix.get(nuage)
                    lp = {"uninterruptablePrice": p, "stockStatus": "Low" if p else None, "minVcpu": 20, "minMemory": 251}
                    return self.rep(200, {"data": {"gpuTypes": [{"id": "NVIDIA H100 80GB HBM3", "lowestPrice": lp}]}})
                if c.get("cloudType") in refus:
                    return self.rep(500, {"error": "There are no instances currently available"})
                etat.pods["pod123"] = {"id": "pod123", "desiredStatus": "RUNNING", "costPerHr": prix[c["cloudType"]]}
                self.rep(201, dict(etat.pods["pod123"]))

            def do_GET(self):
                etat.requetes.append(("GET", self.path, self.headers.get("Authorization"), None))
                pod = etat.pods.get(self.path.rsplit("/", 1)[-1])
                if not pod:
                    return self.rep(404, {"error": "pod not found", "status": 404})
                if pret:
                    pod.update({"publicIp": "198.51.100.9", "portMappings": {"22": 41022}})
                self.rep(200, pod)

            def do_DELETE(self):
                etat.requetes.append(("DELETE", self.path, self.headers.get("Authorization"), None))
                if not garde:
                    etat.pods.pop(self.path.rsplit("/", 1)[-1], None)
                self.rep(200, {})

            def log_message(self, *a):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()


def louer(api, *args, ssh_ok=True):
    maison = tempfile.mkdtemp()
    os.makedirs(f"{maison}/.runpod")
    open(f"{maison}/.runpod/config.toml", "w").write(f'[default]\napi_key = "{FAUSSE}"\n')
    open(f"{maison}/cle.pub", "w").write("ssh-ed25519 AAAAtest essai")
    env = {**os.environ, "HOME": maison, "RUNPOD_REST": api.url + "/v1", "RUNPOD_GRAPHQL": api.url + "/graphql",
           "IMAGE_DIGEST_LU": DIGEST, "SSH_TEST": "true" if ssh_ok else "false", "DEST": f"{maison}/seances"}
    r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "louer-runpod.sh"), "--cle-ssh", f"{maison}/cle.pub",
                        "--nom", "essai", "--periode-s", "0.2", *args], env=env, capture_output=True, text=True, timeout=60)
    return r, maison


def creations(api):
    return [q for q in api.requetes if q[0] == "POST" and q[1] == "/v1/pods"]


class TestLouerRunpod(unittest.TestCase):
    def test_trop_cher_refuse(self):
        api = FausseRunpod({"COMMUNITY": None, "SECURE": 4.50})
        r, _ = louer(api)
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertFalse(creations(api))

    def test_chercher_seulement_secure_sans_stock_community(self):
        api = FausseRunpod()
        r, _ = louer(api, "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("COMMUNITY : aucun stock", r.stdout)
        self.assertIn("serait loué : SECURE à 4.017 $/h", r.stdout)
        self.assertFalse(creations(api))

    def test_creation_community_d_abord_puis_commande(self):
        api = FausseRunpod({"COMMUNITY": 2.69, "SECURE": 3.99})
        r, maison = louer(api)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        c = creations(api)[0]
        self.assertEqual(c[2], f"Bearer {FAUSSE}")
        b = c[3]
        self.assertEqual(b["cloudType"], "COMMUNITY")
        self.assertEqual(b["imageName"], f"ghcr.io/amirk-s/agent-sous-charge-gpu@{DIGEST}")
        self.assertEqual((b["gpuTypeIds"], b["gpuCount"], b["minVCPUPerGPU"], b["minRAMPerGPU"]), (["NVIDIA H100 80GB HBM3"], 1, 16, 64))
        self.assertEqual((b["containerDiskInGb"], b["ports"], b["env"]["PUBLIC_KEY"]), (180, ["22/tcp"], "ssh-ed25519 AAAAtest essai"))
        m = json.load(open(f"{maison}/seances/essai-machine.json"))
        self.assertEqual((m["id"], m["hote"], m["port_ssh"], m["nuage"]), ("pod123", "root@198.51.100.9", 41022, "COMMUNITY"))
        self.assertIn("pod/essai-h100-mac.sh --loueur runpod --id pod123 --hote root@198.51.100.9 --port-ssh 41022", r.stdout)
        self.assertNotIn(FAUSSE, r.stdout + r.stderr)
        self.assertFalse([q for q in api.requetes if q[0] == "DELETE"])

    def test_community_refuse_puis_secure(self):
        api = FausseRunpod({"COMMUNITY": 2.69, "SECURE": 3.99}, refus=("COMMUNITY",))
        r, maison = louer(api)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([c[3]["cloudType"] for c in creations(api)], ["COMMUNITY", "SECURE"])
        self.assertEqual(json.load(open(f"{maison}/seances/essai-machine.json"))["nuage"], "SECURE")

    def test_pas_de_ssh_puis_suppression_verifiee(self):
        api = FausseRunpod(pret=False)
        r, maison = louer(api, "--attente-max-s", "1")
        self.assertEqual(r.returncode, 5, r.stdout)
        self.assertIn(("DELETE", "/v1/pods/pod123"), [(q[0], q[1]) for q in api.requetes])
        self.assertIn("n'existe plus (404)", r.stdout)
        self.assertIn("supprime", json.load(open(f"{maison}/seances/essai-machine.json")))

    def test_suppression_non_confirmee_alerte(self):
        api = FausseRunpod(pret=False, garde=True)
        r, _ = louer(api, "--attente-max-s", "1")
        self.assertEqual(r.returncode, 6, r.stdout)
        self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout)


if __name__ == "__main__":
    unittest.main()
