"""Tests des corrections de la troisième passe de Sol sur la v10 (banc/relecture-sol-corrections-v10-23-11-passe3.md).

P0 : un 404 ou un 410 sur l'instance ne prouve pas son absence ; « absente » seulement avec la liste v1 lue, bien formée
et sans l'identifiant (pod/loueur_outils.py, pod/louer_vast.py, pod/essai-h100-mac.sh). P1 : l'hôte de Vast vient de
VAST_RACINE dans le suivi du Mac ; une fin anormale du test de chaleur (processus tué) mène à la vérification et à la
destruction de la machine (pod/campagne-v10-mac.sh). P2 : « moins de » seulement si le plus petit palier prévu est rejeté.
Aucun appel réseau hors de 127.0.0.1 : https_proxy pointe vers un port mort pour les scripts lancés.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_sol_passe3_23_11
"""
import glob
import hashlib
import http.server
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest

DEPOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DEPOT))
from charge import campagne_v10 as v10  # noqa: E402

BASH = "/bin/bash"
FAUSSE = "cle-de-test-passe3"
PY_TAU = os.path.expanduser("~/.cache/agent-sous-charge/venv-tau/bin/python")
SANS_RESEAU = {"https_proxy": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9", "no_proxy": "127.0.0.1",
               "NO_PROXY": "127.0.0.1"}


class FausseVast:
    """GET /api/v0/instances/<id>/ : `instance` (code, corps) ; GET /api/v1/instances/ : `liste` (code, texte brut) ;
    DELETE : succès. Toutes les requêtes sont notées."""

    def __init__(self, instance=(410, '{"success": false}'), liste=(200, '{"instances": []}')):
        self.instance, self.liste, self.requetes = instance, liste, []
        moi = self

        class H(http.server.BaseHTTPRequestHandler):
            def rep(self, code, texte):
                b = texte.encode()
                self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                moi.requetes.append(("GET", self.path))
                if self.path == "/api/v1/instances/":
                    return self.rep(*moi.liste)
                if self.path.startswith("/api/v0/instances/"):
                    return self.rep(*moi.instance)
                self.rep(404, "{}")

            def do_DELETE(self):
                moi.requetes.append(("DELETE", self.path))
                self.rep(200, '{"success": true}')

            def log_message(self, *a):
                pass

        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.racine = f"http://127.0.0.1:{self.s.server_address[1]}"
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def fermer(self):
        self.s.shutdown(); self.s.server_close()


LISTES_ILLISIBLES = ((500, '{"instances": []}'), (200, "pas du json"), (200, "{}"), (200, '{"instances": "?"}'),
                     (200, '{"instances": {}}'), (200, '{"instances": [{}]}'), (200, '{"instances": [{"id": null}]}'),
                     (200, '{"instances": [{"id": true}]}'), (200, "[]"))


def module(nom, chemin):
    spec = importlib.util.spec_from_file_location(nom, str(chemin))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class P0LoueurOutils(unittest.TestCase):
    """pod/loueur_outils.py etat_vast : 404 ou 410 ne suffisent plus."""

    def setUp(self):
        self.lo = module("loueur_outils_p3", DEPOT / "pod" / "loueur_outils.py")
        self.lo.cle_vast = lambda: "x"

    def etat(self, *reponses):
        rep, urls = list(reponses), []
        self.lo.requete = lambda m, url, *a, **k: (urls.append(url), rep.pop(0))[1]
        return self.lo.etat_vast("7")["etat"], urls

    def test_404_410_avec_liste_illisible_restent_illisibles(self):
        for code in (404, 410):
            for c, t in LISTES_ILLISIBLES:
                try:
                    corps = json.loads(t)
                except ValueError:
                    corps = {"brut": t}
                e, urls = self.etat((code, {}), (c, corps))
                self.assertEqual(e, "illisible", (code, c, t))
                self.assertTrue(urls[1].endswith("/api/v1/instances/"), urls)

    def test_404_410_instance_encore_listee_illisible(self):
        for code in (404, 410):
            self.assertEqual(self.etat((code, {}), (200, {"instances": [{"id": 7}]}))[0], "illisible")

    def test_404_410_avec_liste_qui_prouve_absente(self):
        for code in (404, 410):
            self.assertEqual(self.etat((code, {}), (200, {"instances": [{"id": 8}, {"id": "9"}]}))[0], "absente")
            self.assertEqual(self.etat((code, {}), (200, {"instances": []}))[0], "absente")

    def test_autre_code_illisible_sans_lire_la_liste(self):
        e, urls = self.etat((403, {}))
        self.assertEqual(e, "illisible"); self.assertEqual(len(urls), 1)


class P0LouerVast(unittest.TestCase):
    """pod/louer_vast.py absente() et statut() : même règle, par une fausse API réelle (curl)."""

    def setUp(self):
        self.lv = module("louer_vast_p3", DEPOT / "pod" / "louer_vast.py")

    def jouer(self, instance, liste):
        api = FausseVast(instance, liste)
        self.addCleanup(api.fermer)
        self.lv.API = api.racine + "/api/v0"
        return self.lv.absente("x", 7), self.lv.statut("x", 7), api

    def test_404_410_vide_et_liste_illisible_jamais_absente(self):
        for inst in ((404, "{}"), (410, '{"success": false}'), (200, '{"instances": null}')):
            for liste in LISTES_ILLISIBLES:
                (ok, pourquoi), st, api = self.jouer(inst, liste)
                self.assertFalse(ok, (inst, liste, pourquoi))
                self.assertEqual(st, "illisible", (inst, liste))
                self.assertIn(("GET", "/api/v1/instances/"), api.requetes)

    def test_liste_qui_contient_l_id(self):
        for liste in ('{"instances": [{"id": 7}]}', '{"instances": [{"id": "7"}]}'):
            (ok, pourquoi), st, _ = self.jouer((410, "{}"), (200, liste))
            self.assertFalse(ok); self.assertIn("encore dans la liste v1", pourquoi); self.assertEqual(st, "illisible")

    def test_preuve_complete_absente(self):
        for inst in ((404, "{}"), (410, "{}"), (200, '{"instances": null}')):
            (ok, _), st, _ = self.jouer(inst, (200, '{"instances": [{"id": 8}]}'))
            self.assertTrue(ok, inst); self.assertEqual(st, "absente", inst)


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w") as f:
        f.write(texte)


class P0P1SuiviMac(unittest.TestCase):
    """pod/essai-h100-mac.sh --detruire-seulement : la vérification après DELETE, et l'hôte par VAST_RACINE."""

    def detruire(self, api, racine_seule=False):
        maison = tempfile.mkdtemp(); self.addCleanup(subprocess.run, ["rm", "-rf", maison])
        ecrire(f"{maison}/.config/vastai/vast_api_key", FAUSSE)
        dest = os.path.join(maison, "seances"); ecrire(os.path.join(dest, "t-copie-verifiee.json"), "{}")
        env = {**os.environ, **SANS_RESEAU, "HOME": maison, "DEST": dest, "ATTENTE_VERIF_S": "0"}
        for v in ("VAST_API", "VAST_API_V1", "VAST_RACINE", "OPENROUTER_API_KEY"):
            env.pop(v, None)
        if racine_seule:
            env["VAST_RACINE"] = api.racine + "/"
        else:
            env["VAST_API"] = api.racine + "/api/v0"
        return subprocess.run([BASH, str(DEPOT / "pod" / "essai-h100-mac.sh"), "--loueur", "vast", "--id", "4242", "--nom", "t",
                               "--detruire-seulement"], env=env, capture_output=True, text=True, timeout=90)

    def test_410_puis_liste_en_erreur_ou_mal_formee_alerte(self):
        for liste in ((500, '{"instances": []}'), (200, "pas du json"), (200, '{"instances": {}}'),
                      (200, '{"instances": [{"id": null}]}'), (200, "{}")):
            api = FausseVast((410, '{"success": false}'), liste); self.addCleanup(api.fermer)
            r = self.detruire(api)
            self.assertNotEqual(r.returncode, 0, (liste, r.stdout))
            self.assertIn("LA MACHINE EXISTE PEUT-ÊTRE ENCORE", r.stdout, liste)
            self.assertIn("illisible", r.stdout, liste)
            self.assertNotIn("vérifié : la machine", r.stdout, liste)
            self.assertNotIn(FAUSSE, r.stdout + r.stderr)

    def test_404_et_instance_encore_listee_alerte(self):
        api = FausseVast((404, "{}"), (200, '{"instances": [{"id": 4242}]}')); self.addCleanup(api.fermer)
        r = self.detruire(api)
        self.assertNotEqual(r.returncode, 0); self.assertIn("encore dans la liste v1", r.stdout)

    def test_autre_code_que_200_404_410_illisible(self):
        api = FausseVast((403, "{}"), (200, '{"instances": []}')); self.addCleanup(api.fermer)
        r = self.detruire(api)
        self.assertNotEqual(r.returncode, 0); self.assertIn("illisible", r.stdout)

    def test_preuve_complete_absente(self):
        api = FausseVast((410, "{}"), (200, '{"instances": [{"id": 1}]}')); self.addCleanup(api.fermer)
        r = self.detruire(api)
        self.assertEqual(r.returncode, 0, r.stdout); self.assertIn("vérifié : la machine 4242 n'existe plus", r.stdout)

    def test_vast_racine_choisit_l_hote(self):
        """P1 : sans VAST_API, VAST_RACINE donne l'hôte de la destruction et des deux lectures (v0 et v1)."""
        api = FausseVast((410, "{}"), (200, '{"instances": []}')); self.addCleanup(api.fermer)
        r = self.detruire(api, racine_seule=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(("DELETE", "/api/v0/instances/4242"), api.requetes)
        self.assertIn(("GET", "/api/v0/instances/4242/"), api.requetes)
        self.assertIn(("GET", "/api/v1/instances/"), api.requetes)

    def test_aucun_hote_vast_en_dur_cote_mac(self):
        """P1 : côté Mac (pod/*.sh, pod/*.py ; pas charge/pod/, qui tourne sur la machine louée), console.vast.ai n'apparaît
        hors commentaire que comme défaut de VAST_RACINE."""
        fautes = []
        for f in sorted(glob.glob(str(DEPOT / "pod" / "*.sh")) + glob.glob(str(DEPOT / "pod" / "*.py"))):
            for n, l in enumerate(pathlib.Path(f).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if "console.vast.ai" in l and not l.lstrip().startswith("#") and "VAST_RACINE" not in l:
                    fautes.append(f"{os.path.basename(f)}:{n}")
        self.assertEqual(fautes, [])


def remplir(sortie, valeurs):
    s = (DEPOT / "banc" / "protocole-v10-brouillon.md").read_text()
    for k, v in valeurs.items():
        s = re.sub(rf"`{k} = [^`]*`", f"`{k} = {v}`", s)
    ecrire(sortie, s)


@unittest.skipUnless(os.path.exists(PY_TAU), "venv-tau absent")
class P1ChaleurInterrompue(unittest.TestCase):
    """pod/campagne-v10-mac.sh complet (à sec, CHALEUR_A_SEC=1) : le test de chaleur de A est TUÉ par un signal."""

    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        d = cls.d
        ad = os.path.join(d, "adaptateur"); os.makedirs(ad)
        with open(os.path.join(ad, "adaptateur.safetensors"), "wb") as f:
            f.write(os.urandom(2048))
        # (relance v10, Sol passe 4) le Mac contrôle aussi ce que le lanceur exige : adaptateur.json et la fusion de référence
        ecrire(os.path.join(ad, "adaptateur.json"), "{}")
        ecrire(os.path.join(d, "fusion.json"), "{}")
        sha = hashlib.sha256(pathlib.Path(ad, "adaptateur.safetensors").read_bytes()).hexdigest()
        cls.ad, cls.proto = ad, os.path.join(d, "protocole.md")
        remplir(cls.proto, {"V10_GAGNANT": "26b", "P_V10": "60", "FORME_V10": "2", "ECART_BAS_V10": "0.15", "ECART_HAUT_V10": "sans",
                            "JEU_FINAL_V10": "test", "ADAPTATEUR_V10_SHA256": sha, "SUFFIX_K_V10": "0", "PREFIXE_V10": "5568",
                            "OCCASIONS_V10": "30"})
        cls.graines = os.path.join(d, "graines")
        env = {**os.environ, "GRAINES_DIR": cls.graines, "PYTHONPATH": str(DEPOT)}
        subprocess.run([PY_TAU, "-m", "charge.calendrier", "tirer", "--nom", "officielle-v10"], env=env, cwd=DEPOT,
                       capture_output=True, check=True, timeout=60)
        cls.emp = subprocess.run([PY_TAU, "-c", "from charge import calendrier as c; print(c.empreinte(c.lire_graine('officielle-v10')))"],
                                 env=env, cwd=DEPOT, capture_output=True, text=True, check=True).stdout.strip()
        for x, i in (("a", 21), ("b", 22)):
            ecrire(os.path.join(d, f"loc-{x}.json"), json.dumps({"id": i, "hote": f"root@192.0.2.{i}", "port_ssh": 22, "machine_id": 900 + i}))
        # le faux test de chaleur : A tue son lanceur (pod/chaleur-avant-lancement.sh) par SIGKILL, B est saine
        cls.chaleur = os.path.join(d, "chaleur.sh")
        ecrire(cls.chaleur, '#!/bin/bash\ncase "$(cat "$1")" in *\'"id": 21\'*) kill -9 $PPID; sleep 1; exit 0 ;; esac\nexit 0\n')
        # le faux loueur : « absente » seulement après une destruction demandée, sauf STUB_VIVANTE
        cls.loueur = os.path.join(d, "loueur.sh")
        ecrire(cls.loueur, '#!/bin/bash\nm="$(dirname "$0")/marques"; mkdir -p "$m"; echo "$@" >> "$m/appels"\n'
                           'if [ "$1" = detruire ]; then touch "$m/detruit-$3"; fi\n'
                           'if [ "$1" = etat ]; then if [ -f "$m/detruit-$3" ] && [ -z "${STUB_VIVANTE:-}" ]; then echo \'{"etat": "absente"}\'; '
                           'else echo \'{"etat": "marche"}\'; fi; fi\nexit 0\n')

    def lancer(self, nom, vivante=False):
        dest = os.path.join(self.d, f"dest-{nom}")
        subprocess.run(["rm", "-rf", os.path.join(self.d, "marques")])
        env = {**os.environ, **SANS_RESEAU, "PROTOCOLE_V10": self.proto, "DEST_RACINE": dest, "GRAINES_DIR": self.graines,
               "EMPREINTE_ATTENDUE": self.emp, "SAUTER_IDENTITE_A_SEC": "1", "ROBOTS_PLAFOND_V10_USD": "5", "PY_TAU": PY_TAU,
               "CHALEUR_A_SEC": "1", "CHALEUR_SCRIPT": self.chaleur, "LOUEUR_CMD": f"{BASH} {self.loueur}",
               "CHALEUR_REESSAI_S": "0", "DESTRUCTION_ATTENTE_S": "3"}
        for v in ("VARS_EN_PLUS", "VARS_A_EN_PLUS", "VARS_B_EN_PLUS", "CALME_ATTENDU_A_SEC", "CIBLE_ATTENDU_A_SEC", "STUB_VIVANTE"):
            env.pop(v, None)
        if vivante:
            env["STUB_VIVANTE"] = "1"
        r = subprocess.run([BASH, str(DEPOT / "pod" / "campagne-v10-mac.sh"), "--a-sec", os.path.join(self.d, "wa"), os.path.join(self.d, "wb"),
                            "--nom", nom, "--loc-a", os.path.join(self.d, "loc-a.json"), "--loc-b", os.path.join(self.d, "loc-b.json"),
                            "--adaptateur", self.ad], env=env, capture_output=True, text=True, timeout=300, cwd=DEPOT)
        f = os.path.join(self.d, "marques", "appels")
        appels = pathlib.Path(f).read_text().splitlines() if os.path.exists(f) else []
        journal = pathlib.Path(dest, f"{nom}.log").read_text() if os.path.exists(os.path.join(dest, f"{nom}.log")) else ""
        return r, appels, journal, dest

    def test_chaleur_tuee_machine_verifiee_puis_detruite(self):
        r, appels, j, dest = self.lancer("tuee")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("fin ANORMALE du test de chaleur (code 137, signal 9)", j)
        self.assertIn("detruire vast 21", appels); self.assertIn("detruire vast 22", appels)    # A (tuée) et B (saine)
        self.assertIn("a : fin ANORMALE", j); self.assertIn("par son test ; détruite ici (vérifié)", j)
        self.assertIn("b : saine, rien n'y a tourné ; détruite ici (vérifié)", j)
        self.assertNotIn("MACHINE PEUT-ÊTRE ENCORE LOUÉE", j)
        self.assertFalse(glob.glob(os.path.join(dest, "*.lanceur.log")))                         # rien n'est lancé

    def test_chaleur_tuee_absence_inconnue_alerte_explicite(self):
        r, appels, j, dest = self.lancer("vivante", vivante=True)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("detruire vast 21", appels)
        self.assertIn("ALERTE : MACHINE PEUT-ÊTRE ENCORE LOUÉE ( a b )", j)
        self.assertIn("absence inconnue", pathlib.Path(dest, "vivante-ALERTE.txt").read_text())
        self.assertNotIn("détruite ici (vérifié)", j)
        self.assertFalse(glob.glob(os.path.join(dest, "*.lanceur.log")))

    def test_faux_outils_refuses_hors_a_sec(self):
        t = (DEPOT / "pod" / "campagne-v10-mac.sh").read_text()
        self.assertIn("${CHALEUR_SCRIPT:-}${LOUEUR_CMD:-}", t)


class P2MoinsDe(unittest.TestCase):
    def grille(self, d, lignes, plafond=None):
        ecrire(os.path.join(d, "grille.txt"), "".join(l + "\n" for l in lignes))
        p = os.path.join(d, "plafond-instrument.txt")
        if plafond is not None:
            ecrire(p, plafond)
        elif os.path.exists(p):
            os.remove(p)

    def test_plus_petit_prevu_absent_et_superieur_rejete_pas_de_moins_de(self):
        with tempfile.TemporaryDirectory() as d:
            self.grille(d, ["615 p615 rejete"])
            r = v10.limite_machine(d, "523,615", forme=2)
            self.assertIsNone(r["limite_h"]); self.assertNotIn("moins de", r["texte"])
            self.assertEqual(r["forme"], "aucune conclusion"); self.assertIn("non publiable", r["texte"])

    def test_plus_petit_prevu_autre_etat_pas_de_moins_de(self):
        with tempfile.TemporaryDirectory() as d:
            self.grille(d, ["523 p523 invalide", "615 p615 rejete"])
            r = v10.limite_machine(d, "523,615", forme=2)
            self.assertNotIn("moins de", r["texte"]); self.assertIn("invalide", r["texte"])

    def test_plus_petit_prevu_rejete_moins_de_garde(self):
        with tempfile.TemporaryDirectory() as d:
            self.grille(d, ["523 p523 rejete", "615 p615 rejete"])
            self.assertIn("moins de 31380", v10.limite_machine(d, "523,615", forme=2)["texte"])


if __name__ == "__main__":
    unittest.main()
