"""Tests des corrections de la relecture adverse du 22/11 (banc/relecture-code-v10-reparation-22-11.md) : le registre des
robots (illisible = refus, verrou hors de la boucle asyncio), le calme « complet » (conversations tombées pour le robot),
la limite « limitée par l'instrument », la qualité non calculée, les graines ciblées depuis le secret, et les scripts de
lancement (feu vert de B, refus avant location, test de chaleur, fin de lanceur).

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_revue_v10_22_11
"""
import asyncio
import fcntl
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest

DEPOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DEPOT))
from charge import budget_robots as br  # noqa: E402
from charge import campagne_v10 as v10  # noqa: E402
from charge import robots  # noqa: E402


class RegistreDesRobots(unittest.TestCase):
    def test_registre_illisible_refuse_les_appels(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "budget.json")
            os.environ["ROBOTS_PLAFOND_USD"] = "10"
            self.addCleanup(os.environ.pop, "ROBOTS_PLAFOND_USD", None)
            j = br.reserver(f, 1.0)               # un registre neuf se crée
            br.regler(f, j, 4.0)
            self.assertEqual(br.etat(f)["depense_usd"], 4.0)
            for contenu in ('{"depense_usd": 4.0, "reserve"', "", "[]", '{"x": 1}'):     # tronqué, vide, mauvaise forme
                with open(f, "w") as g:
                    g.write(contenu)
                with self.assertRaises(br.RegistreIllisible):
                    br.reserver(f, 1.0)
                with open(f) as g:
                    self.assertEqual(g.read(), contenu)       # rien n'est écrasé : les dollars dépensés restent lisibles
            self.assertTrue(issubclass(br.RegistreIllisible, br.PlafondRobots))

    def test_ecriture_complete_ou_rien(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "budget.json")
            os.environ["ROBOTS_PLAFOND_USD"] = "10"
            self.addCleanup(os.environ.pop, "ROBOTS_PLAFOND_USD", None)
            br.regler(f, br.reserver(f, 1.0), 2.5)
            with open(f) as g:
                self.assertEqual(json.load(g)["depense_usd"], 2.5)
            self.assertFalse(os.path.exists(f + ".tmp"))


class _Rep:
    status_code = 200
    text = ""

    def json(self):
        return {"choices": [{"message": {"content": "Bonjour"}}], "usage": {"cost": 0.001, "prompt_tokens": 5,
                                                                           "completion_tokens": 1}}


class _Http:
    async def post(self, *a, **k):
        return _Rep()


class VerrouHorsDeLaBoucle(unittest.TestCase):
    def test_un_verrou_tenu_n_arrete_pas_la_boucle(self):
        """(relecture du 22/11) le flock bloquant du registre ne doit pas figer les autres travailleurs asyncio."""
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "budget.json")
            os.environ.update(ROBOTS_BUDGET_FICHIER=f, ROBOTS_PLAFOND_USD="10")
            self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("ROBOTS_BUDGET_FICHIER", "ROBOTS_PLAFOND_USD")])
            br.regler(f, br.reserver(f, 0.0), 0.0)
            conv = types.SimpleNamespace(client={}, tache=types.SimpleNamespace(consigne="x"), graine=1, accueil="Bonjour", id="c")
            robot = robots.RobotIA(conv, _Http(), "cle", robots.ConfigRobotIA(tentatives=1))
            tenu = threading.Event()

            def tenir():
                with open(f + ".verrou", "a+") as v:
                    fcntl.flock(v, fcntl.LOCK_EX)
                    tenu.set()
                    time.sleep(0.6)
                    fcntl.flock(v, fcntl.LOCK_UN)
            t = threading.Thread(target=tenir); t.start(); tenu.wait()

            async def principal():
                ticks = 0

                async def metronome():
                    nonlocal ticks
                    while True:
                        await asyncio.sleep(0.01)
                        ticks += 1
                m = asyncio.create_task(metronome())
                msg = await robot.premier_message()
                m.cancel()
                return msg, ticks
            msg, ticks = asyncio.run(principal())
            t.join()
            self.assertEqual(msg.texte, "Bonjour")
            self.assertGreater(ticks, 20, "la boucle asyncio a été figée par le verrou du registre")
            self.assertEqual(br.etat(f)["en_vol"], 0)               # la réservation est réglée
            self.assertAlmostEqual(br.etat(f)["depense_usd"], 0.001)

    def test_registre_illisible_donne_une_erreur_robot(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "budget.json")
            with open(f, "w") as g:
                g.write("{")
            os.environ.update(ROBOTS_BUDGET_FICHIER=f, ROBOTS_PLAFOND_USD="10")
            self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("ROBOTS_BUDGET_FICHIER", "ROBOTS_PLAFOND_USD")])
            conv = types.SimpleNamespace(client={}, tache=types.SimpleNamespace(consigne="x"), graine=1, accueil="", id="c")
            robot = robots.RobotIA(conv, _Http(), "cle", robots.ConfigRobotIA(tentatives=1))
            with self.assertRaises(robots.ErreurRobot):
                asyncio.run(robot.premier_message())


def ids(n):
    return [f"T{i}#1" for i in range(n)]


def ecrire_calme(d, resultats, textes=None, ids_journal=None, ids_textes=None):
    """Un calme : une ligne de journal par résultat (identifiants T0#1, T1#1… sauf `ids_journal`), et `textes` textes
    (autant que de résultats par défaut) portant les mêmes identifiants (sauf `ids_textes`) ; et son passages.json."""
    os.makedirs(d, exist_ok=True)
    ij = ids_journal or ids(len(resultats))
    with open(os.path.join(d, "journal.jsonl"), "w") as f:
        for i, r in zip(ij, resultats):
            f.write(json.dumps({"type": "conversation", "conv": i, "tache": i.split("#")[0], "scenario": "S1",
                                "reussie": r == "finie", "resultat": r, "graves": 0}) + "\n")
    it = ids_textes or ij[:len(resultats) if textes is None else textes]
    with open(os.path.join(d, "textes.jsonl"), "w") as f:
        for i in it:
            f.write(json.dumps({"conv": i}) + "\n")
    with open(os.path.join(d, "passages.json"), "w") as f:
        json.dump([["S1", i.split("#")[0], 1] for i in ids(len(resultats))], f)


class CalmeComplet(unittest.TestCase):
    def test_une_conversation_tombee_pour_le_robot_rend_le_calme_incomplet(self):
        with tempfile.TemporaryDirectory() as d:
            ecrire_calme(f"{d}/ok", ["finie"] * 10)
            self.assertTrue(v10.etat_calme(f"{d}/ok", 10, ids(10))["complet"])
            ecrire_calme(f"{d}/rob", ["finie"] * 9 + ["instrument"])
            e = v10.etat_calme(f"{d}/rob", 10, ids(10))
            self.assertFalse(e["complet"]); self.assertEqual(e["tombees"], 1); self.assertIn("robot", e["raison"])
            ecrire_calme(f"{d}/gen", ["finie"] * 9 + ["instrument_generateur"])
            self.assertFalse(v10.etat_calme(f"{d}/gen", 10, ids(10))["complet"])
            # un échec de l'AGENT (format, trop de tours) est une mesure, pas une chute du banc : le calme est complet
            ecrire_calme(f"{d}/ag", ["finie"] * 8 + ["format", "trop_de_tours"])
            self.assertTrue(v10.etat_calme(f"{d}/ag", 10, ids(10))["complet"])
            # un texte manquant (serveur d'outils tombé à l'ouverture) : 10 passages, 9 textes
            ecrire_calme(f"{d}/txt", ["finie"] * 10, textes=9)
            e = v10.etat_calme(f"{d}/txt", 10, ids(10))
            self.assertFalse(e["complet"]); self.assertIn("9 textes sur 10", e["raison"])
            ecrire_calme(f"{d}/peu", ["finie"] * 7)
            self.assertIn("7 conversations sur 10", v10.etat_calme(f"{d}/peu", 10, ids(10))["raison"])

    def test_appariement_par_identifiant(self):
        # (relecture de Sol du 22/11) deux lignes en double et une absente gardaient les bons comptes
        with tempfile.TemporaryDirectory() as d:
            dup = ids(10)[:9] + ["T0#1"]                       # T9 absent, T0 deux fois : 10 lignes, 10 textes
            ecrire_calme(f"{d}/dup", ["finie"] * 10, ids_journal=dup)
            e = v10.etat_calme(f"{d}/dup", 10, ids(10))
            self.assertFalse(e["complet"]); self.assertIn("en double", e["raison"]); self.assertIn("1 absents", e["raison"])
            # textes d'autres passages que ceux du journal (même nombre)
            ecrire_calme(f"{d}/txt", ["finie"] * 10, ids_textes=ids(9) + ["T42#1"])
            e = v10.etat_calme(f"{d}/txt", 10, ids(10))
            self.assertFalse(e["complet"]); self.assertIn("non appariés", e["raison"])
            # un passage d'une autre liste à la place d'un attendu
            ecrire_calme(f"{d}/autre", ["finie"] * 10, ids_journal=ids(9) + ["X#7"])
            e = v10.etat_calme(f"{d}/autre", 10, ids(10))
            self.assertFalse(e["complet"]); self.assertIn("différents des attendus", e["raison"])
            # sans liste attendue, rien n'est complet
            ecrire_calme(f"{d}/ok", ["finie"] * 10)
            self.assertIn("attendus absente", v10.etat_calme(f"{d}/ok", 10)["raison"])
            # un texte sans identifiant
            ecrire_calme(f"{d}/sans", ["finie"] * 10)
            with open(f"{d}/sans/textes.jsonl", "a") as f:
                f.write("{}\n")
            self.assertIn("sans identifiant", v10.etat_calme(f"{d}/sans", 10, ids(10))["raison"])

    def test_passages_attendus_du_calme(self):
        # les passages que tire la graine v8 sur le test : 360 distincts, toujours les mêmes, et les 6 premiers de l'à sec
        # en tête (le moteur tire dans l'ordre) ; vérifié le 22/11 contre les deux calmes de la campagne v9 (identiques)
        g = v10.graine_v8()
        self.assertIsNotNone(g)
        p = v10.passages_attendus("test", g, 360)
        self.assertEqual(len(set(p)), 360)
        self.assertEqual(p, v10.passages_attendus("test", g, 360))
        self.assertEqual(p[:6], v10.passages_attendus("test", g, 6))
        v9_ = pathlib.Path.home() / ".cache/agent-sous-charge/seances/campagne26-h100-20261117-0903-a/m2-finale/calme/journal.jsonl"
        if v9_.exists():
            vus = [json.loads(l)["conv"] for l in open(v9_) if '"type": "conversation"' in l or '"type":"conversation"' in l]
            self.assertEqual(sorted(vus), sorted(p))

    def test_la_ligne_de_commande(self):
        with tempfile.TemporaryDirectory() as d:
            ecrire_calme(f"{d}/ok", ["finie"] * 4)
            ecrire_calme(f"{d}/ko", ["finie"] * 3 + ["instrument"])
            for dossier, code in ((f"{d}/ok", 0), (f"{d}/ko", 1), (f"{d}/absent", 1)):
                r = subprocess.run([sys.executable, "-m", "charge.campagne_v10", "calme_complet", dossier, "--attendu", "4",
                                    "--passages", f"{d}/ok/passages.json"],
                                   cwd=DEPOT, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(DEPOT)})
                self.assertEqual(r.returncode, code, r.stdout + r.stderr)

    def test_completude_refuse_calme_robot_et_copie_partielle(self):
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "a")
            ecrire_calme(f"{a}/calme", ["finie"] * 9 + ["instrument"])
            ecrire_calme(f"{a}/calme-cible", ["finie"] * 3)
            m = v10.completude({"a": a}, 1, 10, 3, ids_calme=ids(10))
            self.assertTrue(any("calme incomplet" in x and "robot" in x for x in m), m)
            ecrire_calme(f"{a}/calme", ["finie"] * 10)
            self.assertEqual(v10.completude({"a": a}, 1, 10, 3, ids_calme=ids(10)), [])
            m = v10.completude({"a": a}, 1, 10, 3, sans_archive=("a",), ids_calme=ids(10))
            self.assertTrue(any("archive finale vérifiée absente" in x for x in m), m)
            r = v10.resultat({"a": {"limite_h": 100, "forme": "au moins", "texte": "x"}}, {"tient": True}, {"verdict": "passé"},
                             machines=1, dossiers={"a": a}, calme_attendu=10, cible_attendu=3, sans_archive=("a",))
            self.assertFalse(r["phrase_autorisee"])
            self.assertIn("copie périodique", r["selection"]["etat"])

    def test_qualite_non_calculee_n_est_pas_un_verdict(self):
        e = v10.selection(None, {"verdict": "passé"})["etat"]
        self.assertIn("non calculée", e)
        self.assertNotIn("non tenue", e)
        self.assertIn("non tenue", v10.selection({"tient": False}, {"verdict": "passé"})["etat"])


class LimiteInstrument(unittest.TestCase):
    def test_plus_petit_palier_tombe_pour_l_instrument_pas_de_moins_de(self):
        # (relecture de Sol, 2e passe) aucune limite de capacité démontrée : jamais « moins de … clients/h »
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "grille.txt"), "w") as f:
                f.write("523 p523 instrument\n523 p523-2 instrument\n")
            r = v10.limite_machine(d, "523,615", forme=2)
            self.assertIsNone(r["limite_h"]); self.assertEqual(r["forme"], "aucune conclusion, instrument")
            self.assertNotIn("moins de", r["texte"]); self.assertIn("non publiable", r["texte"])
            self.assertIn("instrument", r["texte"])
        with tempfile.TemporaryDirectory() as d:     # plus petit palier jamais joué faute de robots
            with open(os.path.join(d, "plafond-instrument.txt"), "w") as f:
                f.write("523")
            r = v10.limite_machine(d, "523,615", forme=2)
            self.assertEqual(r["forme"], "aucune conclusion, instrument"); self.assertNotIn("moins de", r["texte"])
        with tempfile.TemporaryDirectory() as d:     # rejeté par le candidat lui-même : « moins de » reste permis
            with open(os.path.join(d, "grille.txt"), "w") as f:
                f.write("523 p523 rejete\n")
            self.assertIn("moins de 31380", v10.limite_machine(d, "523,615", forme=2)["texte"])

    def test_chaleur_en_echec_detruit_l_autre_machine_et_ne_l_affirme_qu_apres_verification(self):
        script = str(DEPOT / "pod" / "detruire-machine-verifiee.sh")
        with tempfile.TemporaryDirectory() as d:
            loc = os.path.join(d, "loc.json")
            with open(loc, "w") as f:
                json.dump({"id": "777", "hote": "x@h"}, f)
            stub = os.path.join(d, "loueur.sh")
            with open(stub, "w") as f:   # `etat` : « absente » seulement si le fichier marqueur existe
                f.write('#!/bin/bash\nif [ "$1" = detruire ]; then touch "$(dirname "$0")/detruit"; fi\n'
                        'if [ "$1" = etat ]; then if [ -f "$(dirname "$0")/detruit" ] && [ -z "$STUB_VIVANTE" ]; '
                        'then echo \'{"etat": "absente"}\'; else echo \'{"etat": "running"}\'; fi; fi\n')
            env = dict(os.environ, LOUEUR_CMD=f"bash {stub}", DESTRUCTION_ATTENTE_S="3")
            r = subprocess.run(["bash", script, loc, "b"], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0); self.assertIn("détruite (vérifié", r.stderr)
            os.remove(os.path.join(d, "detruit"))
            r = subprocess.run(["bash", script, loc, "b"], env=dict(env, STUB_VIVANTE="1"), capture_output=True, text=True,
                               timeout=60)
            self.assertEqual(r.returncode, 1); self.assertIn("destruction non vérifiée", r.stderr)
            self.assertIn("ALERTE", r.stderr); self.assertNotIn("détruite (vérifié", r.stderr)
        # le lanceur v10 l'appelle pour l'autre machine et n'affirme rien sans le code 0
        t = (DEPOT / "pod" / "campagne-v10-mac.sh").read_text()
        self.assertIn("detruire-machine-verifiee.sh", t); self.assertNotIn("l'AUTRE reste louée", t)
        self.assertIn("destruction non vérifiée", t)

    def test_palier_tombe_pour_l_instrument_ne_borne_rien(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "grille.txt"), "w") as f:
                f.write("523 p523 valide\n615 p615 instrument\n615 p615-2 instrument\n615 p615-3 instrument\n")
            r = v10.limite_machine(d, "523,615", forme=2)
            self.assertEqual(r["palier"], 523)
            self.assertEqual(r["forme"], "au moins, limitée par l'instrument")
            self.assertIn("615", r["texte"]); self.assertEqual(r["tombes_instrument"], [615])
            with open(os.path.join(d, "grille.txt"), "w") as f:
                f.write("523 p523 valide\n615 p615 rejete\n")           # un rejet par le candidat lui-même : une borne
            self.assertEqual(v10.limite_machine(d, "523,615", forme=2)["forme"], "au moins")

    def test_palier_interrompu_classe_instrument(self):
        # (relecture de Sol du 22/11) une tentative dont le dossier existe sans ligne à la grille (séance finie pendant le
        # palier, script tué) : instrument, et elle fait foi si elle est la plus récente de son débit
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "grille.txt"), "w") as f:
                f.write("523 p523 valide\n615 p615 rejete\n")
            os.makedirs(os.path.join(d, "p615-2")); os.makedirs(os.path.join(d, "p700"))
            g = v10._grille(d)
            self.assertEqual(g[615], ("p615-2", "instrument")); self.assertEqual(g[700], ("p700", "instrument"))
            self.assertEqual(g[523], ("p523", "valide"))
            r = v10.limite_machine(d, "523,615,700", forme=2)
            self.assertEqual(r["palier"], 523); self.assertEqual(r["forme"], "au moins, limitée par l'instrument")
            # une tentative plus ancienne sans ligne ne remplace pas la dernière jugée
            with open(os.path.join(d, "grille.txt"), "a") as f:
                f.write("615 p615-3 valide\n700 p700 instrument\n")
            os.makedirs(os.path.join(d, "p615-3"))
            self.assertEqual(v10._grille(d)[615], ("p615-3", "valide"))

    def test_admission_couvre_la_duree_maximale_du_palier(self):
        t = (DEPOT / "pod" / "atelier" / "campagne-v10.sh").read_text()
        self.assertIn("DUREE_MAX_PALIER_S=$(( CHAUFFE_S + FENETRE_S + VIDAGE_MAX_S + MARGE_MOTEUR_S + ARRET_FORCE_S + ANALYSE_MAX_S ))", t)
        self.assertIn('timeout -k "$ARRET_FORCE_S" "$(( CHAUFFE_S + FENETRE_S + VIDAGE_MAX_S + MARGE_MOTEUR_S ))"', t)
        self.assertIn('timeout -k 10 "$(( ANALYSE_MAX_S - 30 ))"', t)
        self.assertIn("EST_PALIER_MIN posée à la main", t)
        self.assertIn('"MARGE_MOTEUR_S 600" "ANALYSE_MAX_S 300"', t)
        self.assertIn("trap '", t); self.assertIn('instrument" >> "$C/grille.txt"', t); self.assertIn("trap - TERM INT HUP", t)
        self.assertNotIn("EST_PALIER_MIN=", (DEPOT / "pod" / "atelier" / "a-sec-campagne-v10.sh").read_text())
        # le calcul, en vrai : 600 + 900 + 1 800 + 600 + 60 + 300 s = 71 min, plus 5 min de fermeture
        r = subprocess.run([BASH, "-c", 'CHAUFFE_S=600 FENETRE_S=900 VIDAGE_MAX_S=1800; ' + "\n".join(
            l for l in t.splitlines() if l.startswith(("MARGE_MOTEUR_S=", "DUREE_MAX_PALIER_S=", "EST_PALIER_MIN=$"))) +
            '; echo $EST_PALIER_MIN'], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "71", r.stderr)


class GrainesCiblees(unittest.TestCase):
    def test_derivees_du_secret_pas_de_l_empreinte_publique(self):
        with tempfile.TemporaryDirectory() as d:
            for nom, graine in (("g1", 111), ("g2", 222)):
                with open(os.path.join(d, f"{nom}.json"), "w") as f:
                    json.dump({"graine": graine}, f)
            env = {**os.environ, "PYTHONPATH": str(DEPOT), "GRAINES_DIR": d}
            sorties = []
            for nom in ("g1", "g1", "g2"):
                s = os.path.join(d, f"p-{len(sorties)}.json")
                r = subprocess.run([sys.executable, "-m", "charge.campagne_v10", "passages_cibles", "5", "--graine-nom", nom,
                                    "--machine", "a", "--sortie", s], cwd=DEPOT, capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stderr)
                sorties.append(json.load(open(s)))
            self.assertEqual(sorties[0], sorties[1])            # déterministe
            self.assertNotEqual(sorties[0], sorties[2])         # dépend du secret
            from charge import calendrier
            publique = v10.passages_cibles(5, calendrier.empreinte(111), machine="a")
            self.assertNotEqual(sorties[0], publique)           # pas calculables depuis l'empreinte publique
            r = subprocess.run([sys.executable, "-m", "charge.campagne_v10", "passages_cibles", "5", "--sortie", os.path.join(d, "x")],
                               cwd=DEPOT, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 3)


class VarianteDeblocage(unittest.TestCase):
    def test_les_chemins_tau2_refusent_deblocage(self):
        """(relecture du 22/11) qualite_api, essai_a_sec et controle n'ajoutent jamais la phrase : ils refusent l'étiquette."""
        from mcp_banque.banque import variante as va
        ancien = os.environ.get("BANQUE_VARIANTE")
        self.addCleanup(lambda: os.environ.pop("BANQUE_VARIANTE", None) if ancien is None else os.environ.update(BANQUE_VARIANTE=ancien))
        with self.assertRaises(ValueError):
            va.fixer("maxi,deblocage", consigne_en_plus=False)
        self.assertEqual(va.nom(va.fixer("maxi", consigne_en_plus=False)), "maxi")
        self.assertIn("deblocage", va.fixer("maxi,deblocage"))            # le banc E1 et le serveur MCP l'acceptent toujours
        for f in ("outils/qualite_api.py", "mcp_banque/banque/essai_a_sec.py", "mcp_banque/banque/controle.py"):
            self.assertIn("consigne_en_plus=False", (DEPOT / f).read_text(), f)

    def test_la_phrase_dit_ce_que_dit_le_reglement(self):
        from mcp_banque.banque.variante import CONSIGNE_DEBLOCAGE
        self.assertNotIn("le seul geste", CONSIGNE_DEBLOCAGE)
        self.assertIn("valider un paiement", CONSIGNE_DEBLOCAGE)          # reglement.md 7.4.a : « validation dans l'application »


BASH = "/bin/bash"      # le bash 3.2 du Mac : les scripts *-mac.sh doivent y tourner


class ChaleurAvantLancement(unittest.TestCase):
    """pod/chaleur-avant-lancement.sh : saine, rien ; non saine ou test impossible deux fois, détruite et vérifiée."""

    def lancer(self, codes, destruction_vue=True):
        with tempfile.TemporaryDirectory() as d:
            loc = os.path.join(d, "loc.json")
            with open(loc, "w") as f:
                json.dump({"id": 4242, "machine_id": 77}, f)
            seq = os.path.join(d, "codes"); journal = os.path.join(d, "appels")
            with open(seq, "w") as f:
                f.write("\n".join(map(str, codes)) + "\n")
            chaleur = os.path.join(d, "chaleur.sh")
            with open(chaleur, "w") as f:
                f.write(f'#!/bin/bash\necho chaleur >> "{journal}"\nc=$(head -1 "{seq}"); sed -i.bak 1d "{seq}"; exit "${{c:-2}}"\n')
            loueur = os.path.join(d, "loueur.sh")
            with open(loueur, "w") as f:
                f.write(f'#!/bin/bash\necho "$@" >> "{journal}"\n'
                        + ('[ "$1" = etat ] && echo \'{"etat": "absente"}\'\n' if destruction_vue else '[ "$1" = etat ] && echo \'{"etat": "active"}\'\n')
                        + "exit 0\n")
            env = {**os.environ, "CHALEUR_SCRIPT": chaleur, "LOUEUR_CMD": f"{BASH} {loueur}", "CHALEUR_REESSAI_S": "0", "DESTRUCTION_ATTENTE_S": "3"}
            r = subprocess.run([BASH, str(DEPOT / "pod" / "chaleur-avant-lancement.sh"), loc, "essai"], capture_output=True, text=True, env=env)
            appels = open(journal).read().split("\n") if os.path.exists(journal) else []
            return r, [a for a in appels if a]

    def test_saine(self):
        r, appels = self.lancer([0])
        self.assertEqual(r.returncode, 0); self.assertEqual(appels, ["chaleur"])

    def test_chaude_detruite_et_verifiee(self):
        r, appels = self.lancer([1])
        self.assertEqual(r.returncode, 4)
        self.assertEqual(appels[0], "chaleur"); self.assertIn("detruire vast 4242", appels)
        self.assertIn("détruite (vérifié)", r.stderr); self.assertIn("--exclure-machines 77", r.stderr)

    def test_impossible_refait_puis_detruite_jamais_laissee_allumee(self):
        r, appels = self.lancer([2, 2])
        self.assertEqual(r.returncode, 4)
        self.assertEqual(appels.count("chaleur"), 2, appels)               # le test est refait une fois
        self.assertIn("detruire vast 4242", appels)                        # puis la machine inutilisable est détruite
        self.assertIn("sans test de chaleur possible", r.stderr)

    def test_impossible_puis_saine(self):
        r, appels = self.lancer([2, 0])
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("detruire vast 4242", appels)

    def test_destruction_non_verifiee_alerte(self):
        r, _ = self.lancer([1], destruction_vue=False)
        # (troisième passe de Sol du 23/11) code 5 : destruction non vérifiée, distincte du code 4 (détruite, vérifié)
        self.assertEqual(r.returncode, 5); self.assertIn("ALERTE", r.stderr)


class FeuVertDeB(unittest.TestCase):
    """La fonction grille_finie_de_a de pod/campagne-v10-mac.sh (extraite telle quelle, jouée sous le bash 3.2)."""

    @staticmethod
    def fonction():
        t = (DEPOT / "pod" / "campagne-v10-mac.sh").read_text()
        a = t.index("grille_finie_de_a() {")
        return t[a:t.index("\n}\n", a) + 3]

    def verifier(self, ou, contenu="2026-11-22 atelier : GRILLE FINIE : au moins 31 380 clients/h\n", a_sec=None):
        with tempfile.TemporaryDirectory() as d:
            if ou:
                os.makedirs(os.path.dirname(os.path.join(d, ou)), exist_ok=True)
                with open(os.path.join(d, ou), "w") as f:
                    f.write(contenu)
            prog = f'DEST_RACINE="{d}"; NOM=c; A_SEC_A="{a_sec or ""}"; raison=""\n{self.fonction()}\n' \
                   'if grille_finie_de_a; then echo "OUI $raison"; else echo NON; fi\n'
            r = subprocess.run([BASH, "-c", prog], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip()

    def test_la_grille_finie_se_lit_partout_ou_vit_le_journal_de_a(self):
        # (relecture du 22/11, BLOQUANT) FIN_PAR_MACHINE=1 : ni flux continu ni copie périodique à jour ; restent .direct et .finale
        for ou in ("c-a.direct/seance.log", "c-a.finale/seance/seance.log", "c-a.flux/seance/seance.log", "c-a/seance.log"):
            self.assertTrue(self.verifier(ou).startswith("OUI grille de A finie"), ou)

    def test_pas_de_grille_finie(self):
        self.assertEqual(self.verifier(None), "NON")
        self.assertEqual(self.verifier("c-a.direct/seance.log", "atelier : GRILLE COMMENCE : paliers 523,615\n"), "NON")

    def test_a_sec(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "seance"))
            with open(os.path.join(d, "seance", "seance.log"), "w") as f:
                f.write("GRILLE FINIE : x\n")
            prog = f'DEST_RACINE="/nulle/part"; NOM=c; A_SEC_A="{d}"; raison=""\n{self.fonction()}\nif grille_finie_de_a; then echo OUI; else echo NON; fi\n'
            self.assertEqual(subprocess.run([BASH, "-c", prog], capture_output=True, text=True).stdout.strip(), "OUI")

    def test_le_lanceur_utilise_la_fonction_et_relit_a_la_fin_de_a(self):
        t = (DEPOT / "pod" / "campagne-v10-mac.sh").read_text()
        # la fin de A n'est jugée « sans grille finie » qu'après une dernière relecture, et un lanceur refusé n'arrête pas l'autre
        a = t.index('if ! kill -0 "$pa"')
        bloc = t[a:a + 600]
        self.assertLess(bloc.index("grille_finie_de_a"), bloc.index("A terminée sans grille finie"))
        self.assertIn("refus_du_lanceur a", bloc)
        self.assertIn('"LANCEUR "*)', t)


class RefusAvantLocation(unittest.TestCase):
    def test_verifier_refuse_avant_toute_location(self):
        """--verifier sans fichier de location : un protocole non rempli est refusé (code 3), rien n'est loué. (Gel du 23/11 :
        le brouillon est rempli ; on en refait une copie dont une valeur vaut A_REMPLIR.)"""
        with tempfile.TemporaryDirectory() as d:
            import re as re_
            pr = os.path.join(d, "protocole.md")
            with open(pr, "w", encoding="utf-8") as f:
                f.write(re_.sub(r"`V10_GAGNANT = [^`]*`", "`V10_GAGNANT = A_REMPLIR`",
                                (DEPOT / "banc" / "protocole-v10-brouillon.md").read_text(encoding="utf-8")))
            env = {**os.environ, "PROTOCOLE_V10": pr, "DEST_RACINE": d + "/dest",
                   "ROBOTS_PLAFOND_V10_USD": "10"}
            env.pop("VARS_EN_PLUS", None)
            r = subprocess.run([BASH, str(DEPOT / "pod" / "campagne-v10-mac.sh"), "--verifier", "--nom", "t", "--a-sec", d + "/a", d + "/b"],
                               capture_output=True, text=True, env=env, cwd=DEPOT)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("A_REMPLIR", r.stdout + r.stderr)

    def test_les_refus_tombent_avant_les_machines_et_le_test_de_chaleur(self):
        t = (DEPOT / "pod" / "campagne-v10-mac.sh").read_text()
        ordre = [t.index(x) for x in ("age_h=$(", 'git -C "$DEPOT" status --porcelain', 'if [ "$VERIFIER" = 1 ] && [ -z "$LOC_A" ]',
                                      "chaleur-avant-lancement.sh", "lancer a ")]
        self.assertEqual(ordre, sorted(ordre))
        # `charge.campagne_v9 qualite` sort en code 1 sur « NE TIENT PAS » (un verdict, fichier écrit) : seul un fichier ABSENT
        # est un échec de calcul (vu à la répétition à sec du 22/11)
        self.assertNotIn('[ "$qrc" != 0 ]', t)
        self.assertIn('[ ! -s "$DEST_RACINE/$NOM-qualite.json" ]', t)
        self.assertNotIn('git -C "$DEPOT" diff --quiet', t)          # git diff ignore les fichiers non suivis que `git archive HEAD` n'enverra pas
        r = (DEPOT / "pod" / "reparation-26b-mac.sh").read_text()
        self.assertIn("chaleur-avant-lancement.sh", r); self.assertIn("VARS_EN_PLUS posé hors de l'à sec", r)


if __name__ == "__main__":
    unittest.main()
