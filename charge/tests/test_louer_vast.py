"""pod/louer-vast.sh à sec, contre une fausse API de Vast (aucune location réelle).

  python3 -m unittest charge.tests.test_louer_vast -v
"""
import http.server
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
DIGEST = "sha256:d7290778afda0c698ce131c7a7d0505fa2043ee03890fb3855dc4f93a90a40d5"
FAUSSE = "cle-vast-de-test-0123456789"


def offre(i, prix, **x):
    o = {"id": i, "gpu_name": "H100 SXM", "num_gpus": 1, "gpu_max_power": 700.0, "cuda_max_good": 13.4,
         "cpu_cores_effective": 28.0, "cpu_ram": 257963, "inet_down": 4000.0, "reliability2": 0.992, "disk_space": 600.0,
         "dph_base": prix, "dph_total": prix + 0.0015, "storage_cost": 0.1333, "rentable": True, "geolocation": "Japan, JP",
         "verification": "unverified", "end_date": time.time() + 10 * 3600, "inet_down_cost": 0.002, "inet_up_cost": 0.002}
    o.update(x)
    return o


class FausseVast:
    """Comme le vrai Vast du 09/11 : la liste GET /instances/ répond 410 ; l'instance se lit par GET /instances/<id>/,
    pleine tant qu'elle existe, puis `apres_delete` : « vide » ({"instances": null}), « 404 » ou « 410 »."""

    def __init__(self, offres, devient_running=True, garde_apres_delete=False, relais=False, status_msg_vide=False,
                 apres_delete="vide", liste_garde=False, redemarre=True):
        self.offres, self.requetes, self.instances = offres, [], {}
        # l'arrêt et le redémarrage (PUT /instances/<id> {"state"}) ; redemarre=False : la carte est reprise, l'instance
        # arrêtée ne repart pas ; hors_ligne_jusqua : l'API ne répond pas (le Mac coupé) avant cette heure
        self.redemarre, self.hors_ligne_jusqua = redemarre, 0.0
        self.devient_running, self.garde = devient_running, garde_apres_delete
        self.relais, self.status_msg_vide, self.apres_delete = relais, status_msg_vide, apres_delete
        self.liste_garde = liste_garde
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

            def note(self, c=None):
                etat.requetes.append((self.command, self.path, self.headers.get("Authorization"), c))

            def coupe(self):
                if time.time() < etat.hors_ligne_jusqua:
                    self.rep(503, {"success": False, "error": "hors ligne (faux)"})
                    return True
                return False

            def do_POST(self):
                c = self.corps()
                self.note(c)
                if self.path.endswith("/bundles/"):
                    return self.rep(200, {"offers": etat.offres})
                if self.path.endswith("/ssh"):
                    return self.rep(200, {"success": True, "msg": "SSH key attached successfully"})
                self.rep(404, {})

            def do_PUT(self):
                c = self.corps()
                self.note(c)
                if self.coupe():
                    return
                if "/instances/" in self.path:
                    inst = etat.instances.get(777)
                    if inst is not None and c.get("state") == "stopped":
                        inst["arretee"] = True
                    elif inst is not None and c.get("state") == "running" and etat.redemarre:
                        inst["arretee"] = False
                    return self.rep(200, {"success": True})
                if getattr(etat, "refuse_env", False) and "env" in c:
                    return self.rep(200, {"success": False, "error": "invalid_args", "msg": "docker args refusés"})
                etat.instances[777] = {"id": 777, "actual_status": "loading",
                                       "status_msg": None if etat.status_msg_vide else "Pulling image"}
                self.rep(200, {"success": True, "new_contract": 777})

            def do_GET(self):
                self.note()
                if self.coupe():
                    return
                if self.path.endswith("/users/current/"):   # (21/11) le crédit du compte (--credit-min)
                    return self.rep(200, {"id": 1, "credit": getattr(etat, "credit", 10.0)})
                if self.path == "/api/v1/instances/":  # la liste v1 (09/11)
                    garde = [] if not etat.liste_garde else [{"id": 777}]
                    return self.rep(200, {"success": True, "instances": [{"id": i} for i in etat.instances] or garde})
                if self.path.endswith("/instances/"):
                    return self.rep(410, {"success": False, "error": "deprecated_endpoint"})  # la liste v0 (09/11)
                inst = etat.instances.get(777)
                if inst is None:
                    if etat.apres_delete in ("404", "410"):
                        return self.rep(int(etat.apres_delete), {"success": False})
                    return self.rep(200, {"instances": None})
                if inst.get("arretee"):
                    return self.rep(200, {"instances": {**inst, "actual_status": "exited", "intended_status": "stopped"}})
                if etat.devient_running:
                    if etat.relais:  # hôte sans SSH direct : seulement le relais de Vast
                        inst.update({"actual_status": "running", "public_ipaddr": "203.0.113.7", "ports": None,
                                     "direct_port_start": -1, "ssh_host": "ssh5.vast.ai", "ssh_port": 31337})
                    else:
                        inst.update({"actual_status": "running", "public_ipaddr": "203.0.113.7 ",
                                     "ports": {"22/tcp": [{"HostPort": "40022"}]}})
                self.rep(200, {"instances": inst})

            def do_DELETE(self):
                self.note()
                if self.coupe():
                    return
                if not etat.garde:
                    etat.instances.pop(777, None)
                self.rep(200, {"success": True})

            def log_message(self, *a):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.racine = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        self.url = self.racine + "/api/v0"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()


def louer(api, *args, ssh_ok=True, digest=DIGEST, env_en_plus=None):
    maison = tempfile.mkdtemp()
    os.makedirs(f"{maison}/.config/vastai")
    open(f"{maison}/.config/vastai/vast_api_key", "w").write(FAUSSE)
    open(f"{maison}/cle.pub", "w").write("ssh-ed25519 AAAAtest essai")
    env = {**os.environ, "HOME": maison, "VAST_API": api.url, "IMAGE_DIGEST_LU": digest,
           "SSH_TEST": "true" if ssh_ok else "false", "DEST": f"{maison}/seances", **(env_en_plus or {})}
    r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "louer-vast.sh"), "--cle-ssh", f"{maison}/cle.pub",
                        "--nom", "essai", "--periode-s", "0.2", *args], env=env, capture_output=True, text=True, timeout=60)
    return r, maison


class TestLouerVast(unittest.TestCase):
    def test_offre_trop_chere_refusee(self):
        api = FausseVast([offre(1, 3.10)])
        r, _ = louer(api)
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("dépasse le plafond", r.stdout)
        self.assertFalse([q for q in api.requetes if q[0] == "PUT"])

    def test_filtres_et_moins_chere_au_prix_reel(self):
        api = FausseVast([offre(1, 2.00, cpu_cores_effective=12), offre(2, 2.10, end_date=time.time() + 3600),
                          offre(3, 2.30), offre(4, 2.20, disk_space=100), offre(5, 2.25)])
        r, _ = louer(api, "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('"offre": 5', r.stdout)  # 1 : 12 vCPU ; 2 : 1 h restante ; 4 : 100 Go ; 5 moins chère que 3
        self.assertIn("12 vCPU", r.stdout)
        self.assertIn("disponible encore 1.0 h", r.stdout)
        self.assertFalse([q for q in api.requetes if q[0] == "PUT"])

    def test_reseau_et_fiabilite_assouplis_pour_une_location(self):
        # 26/11 : l'hôte de Washington (588 Mbit/s, fiabilité 0,9617) n'est retenu que si la page de dépense le dit
        offres = [offre(1, 1.70, inet_down=588.0, reliability2=0.9617439), offre(2, 2.30)]
        r, _ = louer(FausseVast(offres), "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('"offre": 2', r.stdout)
        self.assertIn("588 Mbit/s, fiabilité 0.9617439", r.stdout)
        r, _ = louer(FausseVast(offres), "--chercher-seulement", "--reseau-min-mbit", "550", "--fiabilite-min", "0.95")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('"offre": 1', r.stdout)
        r, _ = louer(FausseVast(offres), "--chercher-seulement", "--reseau-min-mbit", "600", "--fiabilite-min", "0.95")
        self.assertIn('"offre": 2', r.stdout)  # 588 < 600 : écartée
        offres_m = [offre(1, 1.60, inet_down=588.0, reliability2=0.9617439, machine_id=999),
                    offre(3, 1.70, inet_down=588.0, reliability2=0.9617439, machine_id=158166), offre(2, 2.30, machine_id=5)]
        r, _ = louer(FausseVast(offres_m), "--chercher-seulement", "--reseau-min-mbit", "550", "--fiabilite-min", "0.95",
                     "--machine", "158166")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('"offre": 3', r.stdout)
        self.assertIn("pas la machine 158166", r.stdout)
        api = FausseVast([offres_m[0], offres_m[2]])
        r, _ = louer(api, "--chercher-seulement", "--machine", "158166")
        self.assertNotIn("offre choisie", r.stdout)
        self.assertFalse([q for q in api.requetes if q[0] == "PUT"])
        for mauvais in (("--reseau-min-mbit", "200"), ("--reseau-min-mbit", "nan"), ("--fiabilite-min", "0.85"),
                        ("--fiabilite-min", "0.99")):
            api = FausseVast(offres)
            r, _ = louer(api, "--chercher-seulement", *mauvais)
            self.assertNotEqual(r.returncode, 0, mauvais)
            self.assertFalse([q for q in api.requetes if q[0] == "PUT"])

    def test_creation_attente_et_commande(self):
        api = FausseVast([offre(9, 2.33)])
        r, maison = louer(api)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        put = [q for q in api.requetes if q[0] == "PUT"][0]
        self.assertEqual(put[1], "/api/v0/asks/9/")
        self.assertEqual(put[2], f"Bearer {FAUSSE}")
        self.assertEqual(put[3]["image"], f"ghcr.io/amirk-s/agent-sous-charge-gpu@{DIGEST}")
        self.assertEqual((put[3]["disk"], put[3]["runtype"]), (180, "ssh_direct"))
        self.assertEqual(put[3]["env"], "--shm-size=440g")   # /dev/shm demandé pour le connecteur natif
        ssh = [q for q in api.requetes if q[1] == "/api/v0/instances/777/ssh"]
        self.assertEqual(ssh[0][3], {"ssh_key": "ssh-ed25519 AAAAtest essai"})
        self.assertFalse([q for q in api.requetes if q[0] == "DELETE"])
        m = json.load(open(f"{maison}/seances/essai-machine.json"))
        self.assertEqual((m["id"], m["hote"], m["port_ssh"]), (777, "root@203.0.113.7", 40022))
        self.assertIn("pod/essai-h100-mac.sh --loueur vast --id 777 --hote root@203.0.113.7 --port-ssh 40022", r.stdout)
        self.assertNotIn(FAUSSE, r.stdout + r.stderr)
        # aucune requête ne touche le compte (seulement offres, une offre, cette instance)
        self.assertTrue(all("/bundles/" in q[1] or "/asks/9/" in q[1] or "/instances/777" in q[1] for q in api.requetes))

    def test_campagne_filtre_a_245_gio_et_borne_le_prix(self):
        # v8 (16/11) : l'offre annonce 252 Go, le conteneur en a 684 ; la machine mesure ses 500 Gio et s'arrête sinon ;
        # 200 Go : écartée ; le prix horaire est borné pour 540 + 40 min sous 20 $ (2,048 $/h)
        api = FausseVast([offre(9, 1.75, end_date=time.time() + 12 * 3600), offre(10, 1.60, cpu_ram=200 * 1024, end_date=time.time() + 12 * 3600)])
        r, _ = louer(api, "--seance", "campagne", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("écartée (200 Go de RAM)", r.stdout)
        self.assertIn('"offre": 9', r.stdout)
        recherche = [q for q in api.requetes if q[0] == "POST" and q[1].endswith("/bundles/")][0]
        self.assertEqual(recherche[3]["cpu_ram"], {"gte": 245 * 1024})
        r, _ = louer(FausseVast([offre(9, 2.20, end_date=time.time() + 12 * 3600)]), "--seance", "campagne", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("dépasse le plafond de 2.05 $/h", r.stdout)

    def test_mise_au_point_borne_le_prix_pour_150_min(self):
        # 150 + 40 min sous 7 $ : 2,147 $/h ; 245 Go comme la campagne (la machine mesure ses 500 Gio)
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 6 * 3600)])
        r, _ = louer(api, "--seance", "mise-au-point", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        recherche = [q for q in api.requetes if q[0] == "POST" and q[1].endswith("/bundles/")][0]
        self.assertEqual(recherche[3]["cpu_ram"], {"gte": 245 * 1024})
        r, _ = louer(FausseVast([offre(9, 2.30, end_date=time.time() + 6 * 3600)]), "--seance", "mise-au-point", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("dépasse le plafond de 2.15 $/h", r.stdout)

    def test_cloture_reduite_borne_le_prix(self):
        # 6 $ tout compris, arrêt dur à 5 $ : le prix borné à 2,0 $/h (au moins 2 h 30 de location) ; une offre de 4 h au moins
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)])
        r, _ = louer(api, "--seance", "cloture", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r, _ = louer(FausseVast([offre(9, 2.05, end_date=time.time() + 5 * 3600)]), "--seance", "cloture", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("dépasse le plafond de 2.00 $/h", r.stdout)

    def attendre(self, cond, s=40):
        for _ in range(int(s * 10)):
            if cond():
                return True
            time.sleep(0.1)
        return False

    def test_cloture_budget_un_seul_reglage(self):
        # le budget de la clôture vient de pod/budget-cloture.env (8 $, oui d'Amir du 18/11) : au-delà, refusé
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)]), "--seance", "cloture", "--plafond-seance", "8.5", "--chercher-seulement")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("8 $ au plus", r.stderr)
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)]), "--seance", "cloture", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("(8.00 $ tout compris", r.stdout)

    def test_cloture_trafic_inconnu_ou_trop_cher(self):
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600, inet_down_cost=None)]), "--seance", "cloture", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("ne dit pas le prix de son trafic", r.stdout)
        # le pire cas : 90 Go descendants + 3 × 10 Go montants ; 0,004 × 90 + 0,002 × 30 = 0,42 $ > 0,40 $ : écartée
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600, inet_down_cost=0.004)]), "--seance", "cloture", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("trafic au pire 0.42 $", r.stdout)
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600, inet_down_cost=0.0037)]), "--seance", "cloture", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout)                         # 0,393 $ : retenue

    def location(self, api, plafond, ssh_ok=True, **env):
        e = {"GARDE_APRES_S": "1", "GARDE_PERIODE_S": "0.3", "GARDE_ATTENTE_S": "0.2", **env}
        r, maison = louer(api, "--seance", "cloture", "--plafond-seance", plafond, "--budget-min-min", "0", ssh_ok=ssh_ok, env_en_plus=e)
        return r, maison, f"{maison}/seances/essai-machine.json"

    def test_cloture_fin_de_la_machine_armee_au_demarrage(self):
        """Troisième relecture de Sol (A) : la fin de la machine part dans le script onstart de la CRÉATION, avec l'échéance
        absolue (l'heure notée avant la création, la réserve déduite) ; jouée ici telle quelle, le Mac « coupé » avant tout
        SSH : à l'échéance, la machine s'ARRÊTE (pas de séance, pas de preuve), jamais détruite."""
        import base64, gzip, re
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)])
        t0 = time.time()
        r, maison, f = self.location(api, "1.91")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        m = json.load(open(f))
        self.assertLessEqual(t0 - 1, m["debut_facturation"])
        self.assertAlmostEqual(m["reserve_trafic_usd"], 0.002 * 90 + 0.002 * 30 + 0.05 + 0.1333 * 180 * 48 / 720, places=3)
        self.assertAlmostEqual(m["fin_absolue"], m["debut_facturation"] + (1.91 - m["reserve_trafic_usd"]) / m["prix_h"] * 3600, delta=1.5)
        put = [q for q in api.requetes if q[0] == "PUT" and "/asks/" in q[1]][0][3]
        o = put["onstart"]
        self.assertIn(f"FIN_ABSOLUE_EPOCH={m['fin_absolue']} ", o)
        self.assertLess(len(o), 16000)                                      # la limite de Vast (16 Ko)
        script = gzip.decompress(base64.b64decode(re.search(r"echo (\S+) \| base64 -d", o).group(1))).decode()
        self.assertEqual(script, open(os.path.join(DEPOT, "charge", "pod", "fin_machine.sh")).read())
        w = tempfile.mkdtemp()
        open(os.path.join(w, "fin_machine.sh"), "w").write(script)
        subprocess.run(["bash", os.path.join(w, "fin_machine.sh")], timeout=60,
                       env={**os.environ, "W": w, "FIN_ABSOLUE_EPOCH": str(int(time.time()) + 1), "SIMULATION": "1",
                            "ATTENTE_PREUVE_S": "1", "MARGE_S": "0", "PERIODE_S": "0.2"})
        self.assertEqual(open(os.path.join(w, "fin", "action")).read().strip(), "arret")
        self.assertIn(f"--location {f}", r.stdout)

    def test_cloture_garde_ne_detruit_jamais_arrete_une_instance_muette(self):
        """(C) La garde du Mac ne détruit jamais : à l'échéance + GARDE_APRES_S, l'instance tourne encore et son SSH ne
        répond pas : ARRÊT (vérifié) et alerte."""
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)])
        r, maison, f = self.location(api, "1.91")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        m = json.load(open(f)); m["hote"] = "root@192.0.2.9"; m["port_ssh"] = 9; json.dump(m, open(f, "w"))   # muette
        al = f"{maison}/seances/essai-ALERTE.txt"
        self.assertTrue(self.attendre(lambda: os.path.exists(al) and api.instances[777].get("arretee"), 90),
                        open(f"{maison}/seances/essai-garde.log").read())
        self.assertIn("ARRÊT par la garde (rien n'est détruit)", open(al).read())
        self.assertTrue(self.attendre(lambda: "garde terminée" in open(f"{maison}/seances/essai-garde.log").read()
                                      or "arrêtée (vérifié)" in open(f"{maison}/seances/essai-garde.log").read(), 30))
        self.assertFalse([q for q in api.requetes if q[0] == "DELETE"])

    def test_cloture_garde_s_efface_quand_la_machine_se_detruit(self):
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)])
        r, maison, f = self.location(api, "1.95", GARDE_APRES_S="600")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        api.instances.pop(777)                                              # la machine s'est détruite d'elle-même
        self.assertTrue(self.attendre(lambda: "garde terminée" in open(f"{maison}/seances/essai-garde.log").read(), 30))
        self.assertFalse([q for q in api.requetes if q[0] in ("DELETE",) or (q[0] == "PUT" and "/instances/" in q[1])])

    def test_campagne_ecarte_la_machine_deja_louee(self):
        offres = [offre(9, 1.60, machine_id=111, end_date=time.time() + 12 * 3600), offre(10, 1.75, machine_id=222, end_date=time.time() + 12 * 3600)]
        r, _ = louer(FausseVast(offres), "--seance", "campagne", "--exclure-machines", "111", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("machine 111 déjà louée", r.stdout)
        self.assertIn('"offre": 10', r.stdout)
        self.assertIn('"machine_id": 222', r.stdout)

    def test_r1_prefere_l_hote_entier(self):
        # la moins chère loue 1/8 de l'hôte ; avec --preferer-hote-entier, l'offre qui loue l'hôte entier passe d'abord
        offres = [offre(9, 2.10, cpu_ram=684 * 1024, gpu_frac=0.125), offre(10, 2.40, cpu_ram=900 * 1024, gpu_frac=1.0)]
        r, _ = louer(FausseVast(offres), "--seance", "r1", "--chercher-seulement")
        self.assertIn('"offre": 9', r.stdout)
        r, _ = louer(FausseVast(offres), "--seance", "r1", "--preferer-hote-entier", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('"offre": 10', r.stdout)
        self.assertIn('"gpu_frac": 1.0', r.stdout)

    def test_r1_reduite_hote_entier_par_defaut_et_500_gio(self):
        offres = [offre(9, 2.10, cpu_ram=684 * 1024, gpu_frac=0.125), offre(10, 2.40, cpu_ram=900 * 1024, gpu_frac=1.0),
                  offre(11, 1.90, gpu_frac=1.0)]   # 252 Gio : écartée
        r, _ = louer(FausseVast(offres), "--seance", "r1-reduite", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('"offre": 10', r.stdout)
        self.assertIn("écartée (252 Go de RAM)", r.stdout)

    def test_folie_ne_filtre_plus_a_500_gio(self):
        # 11/11 : l'offre annonce 252 Go (cpu_ram), le conteneur en a 684 ; la folie mesure et choisit l'hôte elle-même
        r, _ = louer(FausseVast([offre(9, 2.03, cpu_ram=257963)]), "--seance", "folie", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('"offre": 9', r.stdout)

    def test_folie_252_prend_les_machines_de_252_gio(self):
        offres = [offre(9, 2.03, cpu_ram=257963), offre(10, 1.80, cpu_ram=200 * 1024)]   # 252 Go (Japon, 11/11) ; 200 : écartée
        r, maison = louer(FausseVast(offres), "--seance", "folie-252", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('"offre": 9', r.stdout)
        self.assertIn("écartée (200 Go de RAM)", r.stdout)

    def test_folie_252_enchaine_son_lanceur(self):
        r, maison = louer(FausseVast([offre(9, 2.03, cpu_ram=257963)]), "--seance", "folie-252")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pod/folie-252-h100-mac.sh --loueur vast --id 777", r.stdout)

    def test_folie2_minuterie_selon_le_prix(self):
        # plafond de 7 $ pour la séance : la minuterie vient du prix de l'offre (démarrage et robots déduits), 180 au plus
        import re
        from pod.louer_vast import minuterie_folie2
        self.assertEqual(minuterie_folie2(2.0, 7.0), 180)
        self.assertEqual(minuterie_folie2(2.75, 7.0), 143)
        r, _ = louer(FausseVast([offre(9, 2.70, cpu_ram=257963)]), "--seance", "folie2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pod/folie2-h100-mac.sh --loueur vast --id 777", r.stdout)
        d = int(re.search(r"--env DUREE_MAX_MIN=(\d+)", r.stdout).group(1))
        prix = float(re.search(r"minuterie de \d+ min \(([\d.]+) \$/h", r.stdout).group(1))
        self.assertEqual(d, minuterie_folie2(prix, 7.0))
        self.assertLessEqual(prix * (d + 8) / 60 + 0.05, 7.0)

    def test_folie2_refuse_si_le_plafond_ne_paie_pas_deux_heures(self):
        r, _ = louer(FausseVast([offre(9, 2.70, cpu_ram=257963)]), "--seance", "folie2", "--plafond-seance", "4")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("rien n'est loué", r.stdout)

    def test_shm_refuse_puis_creation_sans(self):
        api = FausseVast([offre(9, 2.33)])
        api.refuse_env = True
        r, maison = louer(api)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        puts = [q for q in api.requetes if q[0] == "PUT"]
        self.assertEqual([("env" in q[3]) for q in puts], [True, False])
        self.assertIn("nouvel essai sans", r.stdout)

    def test_echec_puis_destruction_verifiee(self):
        api = FausseVast([offre(9, 2.33)], devient_running=False)
        r, maison = louer(api, "--attente-max-s", "1")
        self.assertEqual(r.returncode, 5, r.stdout)
        self.assertIn(("DELETE", "/api/v0/instances/777"), [(q[0], q[1]) for q in api.requetes])
        self.assertIn("n'existe plus (", r.stdout)
        self.assertIn("detruite", json.load(open(f"{maison}/seances/essai-machine.json")))

    def test_ssh_muet_puis_destruction(self):
        api = FausseVast([offre(9, 2.33)])
        r, _ = louer(api, "--attente-max-s", "1", ssh_ok=False)
        self.assertEqual(r.returncode, 5, r.stdout)
        self.assertIn("pas de SSH", r.stdout)

    def test_destruction_non_confirmee_alerte(self):
        api = FausseVast([offre(9, 2.33)], devient_running=False, garde_apres_delete=True)
        r, _ = louer(api, "--attente-max-s", "1")
        self.assertEqual(r.returncode, 6, r.stdout)
        self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout)

    def test_defaut_1_status_msg_vide_ne_fait_pas_tomber_le_filet(self):
        """09/11 : `status_msg` à None faisait planter le script avant le filet ; la machine restait vivante."""
        api = FausseVast([offre(9, 2.33)], devient_running=False, status_msg_vide=True)
        r, _ = louer(api, "--attente-max-s", "1")
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn(("DELETE", "/api/v0/instances/777"), [(q[0], q[1]) for q in api.requetes])

    def test_defaut_2_ssh_par_le_relais(self):
        """09/11 : hôte sans SSH direct (direct_port_start -1, ports None) : on passe par ssh_host:ssh_port."""
        api = FausseVast([offre(9, 2.33)], relais=True)
        r, maison = louer(api)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        m = json.load(open(f"{maison}/seances/essai-machine.json"))
        self.assertEqual((m["hote"], m["port_ssh"]), ("root@ssh5.vast.ai", 31337))
        self.assertIn("--hote root@ssh5.vast.ai --port-ssh 31337", r.stdout)

    def test_defaut_3_liste_410_destruction_lue_sur_l_instance(self):
        """09/11 : GET /instances/ répond 410 ; la destruction se vérifie sur l'instance (vide, 404 ou 410)."""
        for apres in ("vide", "404", "410"):
            api = FausseVast([offre(9, 2.33)], devient_running=False, apres_delete=apres)
            r, _ = louer(api, "--attente-max-s", "1")
            self.assertEqual(r.returncode, 5, f"{apres} : {r.stdout}")
            self.assertIn("n'existe plus (", r.stdout)
            self.assertNotIn(("GET", "/api/v0/instances/"), [(q[0], q[1]) for q in api.requetes])

    def test_liste_v1_qui_garde_l_instance_empeche_de_conclure(self):
        """L'instance se lit vide mais la liste v1 la montre encore : pas de conclusion, alerte."""
        api = FausseVast([offre(9, 2.33)], devient_running=False, liste_garde=True)
        r, _ = louer(api, "--attente-max-s", "1")
        self.assertEqual(r.returncode, 6, r.stdout)
        self.assertIn("encore dans la liste v1", r.stdout)
        self.assertIn(("GET", "/api/v1/instances/"), [(q[0], q[1]) for q in api.requetes])

    def test_image_changee_au_registre(self):
        api = FausseVast([offre(9, 2.33)])
        r, _ = louer(api, digest="sha256:" + "0" * 64)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("a changé au registre", r.stdout)
        self.assertEqual(api.requetes, [])


if __name__ == "__main__":
    unittest.main()
