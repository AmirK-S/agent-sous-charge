"""Le plafond épinglé puis son A/B/B/A (charge/plafond_epinglage.py, grille pod/atelier/grilles/plafond-epinglage.yaml,
page pod/page-depense-plafond-epinglage.md) : la grille (réglages de la base, aucune condition, ordre, durées et coût en
tête), le budget (ce qui tient dans le crédit et ce qui n'y tient pas), les règles de la recherche et de la confirmation,
et le déroulé contre un faux balayage (contrôles stricts à chaque passage, arrêts écrits avant, reprise)."""
import copy
import gzip
import json
import math
import os
import re
import shutil
import sys
import tempfile
import unittest

from charge import jonction_essai as je
from charge import plafond_epinglage as pe
from charge import x30

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRILLE = os.path.join(DEPOT, "pod", "atelier", "grilles", "plafond-epinglage.yaml")
PAGE = os.path.join(DEPOT, "pod", "page-depense-plafond-epinglage.md")
L = 6112
T, S, C = x30.TENU, x30.SATURE, x30.CHAUFFE


def balayer():
    sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
    import balayer as b
    return b


def grille():
    return balayer().charger_grille(GRILLE)


class Grille(unittest.TestCase):
    def test_la_grille_se_charge(self):
        a = pe.valider(grille())
        self.assertEqual((a["depart"], a["pas"], a["bas_connu"], a["recherche_max"], a["graine_recherche"], a["graines_abab"]),
                         (707, 1.15, 615, 2, 7310311, [7310521, 7310522]))

    def test_la_base_est_celle_de_l_epinglage_du_21_11(self):
        """Deux FP8 sous MPS, ancien runner, MTP 3, MNS 64, MBT 4096, u 0,47 : les réglages validés de epinglage-jonction.yaml,
        à la jonction près."""
        b = balayer()
        g = grille()
        gj = b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "epinglage-jonction.yaml"))
        par = lambda gg: {c["NOM"]: {k: v for k, v in c.items() if k in x30.CLES and k != "NOM"} for c in gg["configs"]}  # noqa: E731
        p, j = par(g), par(gj)
        self.assertEqual(p["pe-temoin"], j["jt-temoin"])
        self.assertEqual(p["pe-epingle"], j["jt-epingle"])
        for c in p.values():
            self.assertEqual((c["N_INSTANCES"], c["MPS"], c["POIDS"], c["MTP_K"], c["MNS"], c["MBT"], c["U_INSTANCE"]), (2, 1, "fp8", 3, 64, 4096, 0.47))
            self.assertIn("VLLM_USE_V2_MODEL_RUNNER=0", c["ENV_EN_PLUS"])
        self.assertIn("AGENT_EPINGLER_PREFIXE=6112", p["pe-epingle"]["ENV_EN_PLUS"])
        self.assertIn("AGENT_JONCTION=6112", p["pe-temoin"]["ENV_EN_PLUS"])

    def test_aucune_condition(self):
        t = open(GRILLE, encoding="utf-8").read()
        corps = t.split("\nnom:", 1)[1]
        for k in ("si_tient", "si_plante", "si_marge", "temoin_seul", "alterne"):
            self.assertNotIn(k, corps)
        for k in pe.INTERDITS:
            g = grille(); g["configs"][1][k] = "pe-temoin" if k != "temoin_seul" else True
            with self.assertRaises(x30.ErreurConfig, msg=k):
                pe.valider(g)

    def test_refus(self):
        cas = []
        g = grille(); g["configs"][1]["MNS"] = 48; cas.append(g)                                  # autre chose que la jonction
        g = grille(); g["configs"][0]["ENV_EN_PLUS"] = "VLLM_USE_V2_MODEL_RUNNER=0 AGENT_EPINGLER_PREFIXE=6112"; cas.append(g)
        g = grille(); g["configs"][1]["ENV_EN_PLUS"] = "VLLM_USE_V2_MODEL_RUNNER=0 AGENT_EPINGLER_PREFIXE=6112 AGENT_JONCTION=6112"; cas.append(g)
        g = grille(); g["plafond_epingle"]["depart"] = 600; cas.append(g)                         # sous le palier connu
        g = grille(); g["plafond_epingle"]["graines_abab"] = [7310311, 1]; cas.append(g)          # la graine de la recherche
        g = grille(); g["plafond_epingle"]["inconnu"] = 1; cas.append(g)
        g = grille(); g["configs"].append(dict(g["configs"][0], NOM="pe-autre")); cas.append(g)   # une 3e configuration
        for k, gx in enumerate(cas):
            with self.assertRaises(x30.ErreurConfig, msg=k):
                pe.valider(gx)

    def test_echelle_a_sec_seulement(self):
        os.environ["X30_PLAFOND_ECHELLE"] = "0.1"
        try:
            os.environ.pop("A_SEC", None)
            with self.assertRaises(x30.ErreurConfig):
                pe.valider(grille())
            os.environ["A_SEC"] = "1"
            a = pe.valider(grille())
            self.assertEqual((a["depart"], a["bas_connu"], a["echelle"]), (71, 62, 0.1))
        finally:
            os.environ.pop("X30_PLAFOND_ECHELLE", None); os.environ.pop("A_SEC", None)

    @staticmethod
    def lignes_de_cout(texte, debut):
        """(lignes, minutes attendues, minutes au pire, $ attendus, $ au pire) des lignes « k. … [P] M min [P$] X $ »."""
        n = ma = mp = 0
        att = pire = 0.0
        for l in texte.splitlines():
            m = re.search(r"(?:\[(\d+)\] )?(\d+) min +(?:\[([\d,]+)\] )?([\d,]+) \$\s*$", l)
            if not m or not re.search(debut, l):
                continue
            n += 1
            ma += int(m.group(2)); mp += int(m.group(1) or m.group(2))
            att += float(m.group(4).replace(",", ".")); pire += float((m.group(3) or m.group(4)).replace(",", "."))
        return n, ma, mp, round(att, 2), round(pire, 2)

    def test_ordre_durees_et_cout_en_tete(self):
        t = open(GRILLE, encoding="utf-8").read()
        n, ma, mp, att, pire = self.lignes_de_cout(t, r"^#   \d\.")
        self.assertEqual((n, ma, mp), (8, 160, 217))
        self.assertAlmostEqual(att, 4.27, delta=0.02)
        self.assertAlmostEqual(att, ma * 1.60 / 60, delta=0.03)
        self.assertAlmostEqual(pire, mp * 1.60 / 60, delta=0.05)
        for x in ("Attendu ≈ 2 h 40 ≈ 4,3 $", "au pire ≈ 3 h 37 ≈ 5,8 $", "signal_abb", "chauffe 360 s fixe, fenêtre 300 s",
                  "AUTO_SCRIPT=pod/atelier/plafond-epinglage.sh", "--sans-robots", "707", "813", "659"):
            self.assertIn(x, t)
        # les durées que le code pose lui-même (et non le script d'enchaînement)
        self.assertEqual(je.durees_essai(), {"X30_MOTEUR_CHAUFFE_S": "360", "X30_MOTEUR_CHAUFFE_MAX_S": "360", "X30_MOTEUR_FENETRE_S": "300"})
        # l'ordre de la grille est celui que le code joue (premier passage, puis les deux suites possibles)
        a = pe.valider(grille())
        self.assertEqual(pe.prochain_debit([], a), 707)
        self.assertEqual(pe.prochain_debit([(707, T)], a), 813)
        self.assertEqual(pe.prochain_debit([(707, S)], a), 659)


class Budget(unittest.TestCase):
    """Le crédit Vast de 6,50 $ : la location à 6,50 $ tout compris, sans robots ; à 1,60 $/h et 1,65 $ de réserve (trafic
    0,05 $, disque arrêté 48 h 1,60 $), les cinq passages attendus tiennent, le sixième (A2) non."""
    PLAFOND, RESERVE, PRIX = 6.50, 1.65, 1.60

    def echeance(self, prix=PRIX, reserve=RESERVE):
        e = x30.echeance(0, prix, reserve, plafond=self.PLAFOND, arret_dur=self.PLAFOND - 1)
        return e["fin_absolue"] / 60, e["fin_seance"] / 60

    def test_cinq_passages_tiennent_le_sixieme_non(self):
        fin_abs, fin_seance = self.echeance()
        self.assertAlmostEqual(fin_abs, 4.85 / 1.60 * 60, delta=0.1)       # 182 min de location au plus
        besoin = pe.PASSAGE_MIN + 5                                        # un passage et la fermeture de l'atelier
        debut = lambda k: 26 + 1 + 1 + (k - 1) * pe.PASSAGE_MIN          # noqa: E731  (ouverture 26, pilote 1, carte 1)
        self.assertLessEqual(debut(5) + besoin, fin_seance)                # B2 : joué
        self.assertGreater(debut(6) + besoin, fin_seance)                  # A2 : refusé faute de temps (dit dans la page)
        # au pire de l'ouverture (35 min), avec les passages mesurés (23,5 min), B2 tient encore
        self.assertLessEqual(35 + 1 + 1 + 4 * 23.6 + besoin + 2, fin_seance)   # 2 min de marge réelle
        # la location : plafond + réserve dans le crédit (6,50 $), destruction avant la fin absolue
        self.assertLessEqual(self.PLAFOND, 6.50)

    def test_page_de_depense(self):
        t = open(PAGE, encoding="utf-8").read()
        for x in ("--plafond-seance 6.5", "--plafond 1.61", "--budget-min-min 181", "--credit-min 6.5", "AUTO_APRES_MIN=1", "--sans-robots", "--exclure-machines 154066",
                  "AUTO_SCRIPT=pod/atelier/plafond-epinglage.sh", "6,50 $", "≈ 4,3 $", "A2", "≈ 12 h", "131,4"):
            self.assertIn(x, t, x)
        self.assertNotIn("—", t)
        # 181 min de location (le minimum demandé à louer_vast.py) : B2 tient au chiffrage, et au pire de l'ouverture avec
        # le plus long des passages mesurés (23,6 min), avec 2 min de marge (seconde relecture de Sol)
        fin_seance = 181 - 17
        self.assertLessEqual(26 + 1 + 1 + 4 * pe.PASSAGE_MIN + pe.PASSAGE_MIN + 5, fin_seance)
        self.assertLessEqual(35 + 1 + 1 + 4 * 23.6 + pe.PASSAGE_MIN + 5 + 2, fin_seance)


class LocationSansRobots(unittest.TestCase):
    """louer_vast.py --seance x30 --sans-robots : la réserve sans les 1,50 $ des robots, le fichier de la location le dit,
    lire_location.py le rend (LOC_SANS_ROBOTS=1) et pod/x30-26b-mac.sh impose ROBOTS_PLAFOND_USD=0 AUTO_QUALITE=0 après
    VARS_EN_PLUS ; refusé hors de x30."""

    def test_reserve_fichier_et_lecture(self):
        import subprocess
        import time
        from charge.tests.test_louer_vast import FausseVast, louer, offre
        api = FausseVast([offre(9, 1.55, end_date=time.time() + 12 * 3600, inet_down_cost=0, inet_up_cost=0)])   # trafic gratuit, comme le 21/11
        r, maison = louer(api, "--seance", "x30", "--plafond-seance", "6.5", "--plafond", "1.61", "--budget-min-min", "181",
                          "--credit-min", "6.5", "--sans-robots", env_en_plus={"GARDE_APRES_S": "1", "GARDE_PERIODE_S": "0.3"})
        try:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            f = f"{maison}/seances/essai-machine.json"
            m = json.load(open(f))
            self.assertEqual((m["plafond_usd"], m.get("sans_robots"), m.get("reserve_robots_usd")), (6.5, True, 0.0))
            self.assertAlmostEqual(m["reserve_trafic_usd"], 0.05 + 0.1333 * 180 * 48 / 720, places=3)   # ≈ 1,65 $, sans les robots
            self.assertIn("sans robots", r.stdout)
            sortie = subprocess.run(["/bin/bash", "-c", 'eval "$(python3 "$1" "$2")"; echo "$LOC_OK|$LOC_SANS_ROBOTS|$LOC_PLAFOND"', "_",
                                     os.path.join(DEPOT, "pod", "atelier", "lire_location.py"), f], capture_output=True, text=True).stdout
            self.assertEqual(sortie.strip(), "1|1|6.5")
        finally:
            try:
                os.kill(int(open(f"{maison}/seances/essai-garde.pid").read()), 15)
            except (OSError, ValueError):
                pass
        r, _ = louer(FausseVast([offre(9, 1.58, end_date=time.time() + 12 * 3600)]), "--seance", "cloture", "--sans-robots", "--chercher-seulement")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--sans-robots", r.stderr)
        # trop court : 181 min de location au moins (les cinq passages attendus), sinon rien n'est loué (trafic payant ici)
        r, _ = louer(FausseVast([offre(9, 1.55, end_date=time.time() + 12 * 3600)]), "--seance", "x30", "--plafond-seance", "6.5",
                     "--plafond", "1.61", "--budget-min-min", "181", "--sans-robots", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("ne paient que", r.stdout)
        # le crédit du compte sous 6,50 $ : rien n'est loué, avant même de chercher une offre
        api = FausseVast([offre(9, 1.55, end_date=time.time() + 12 * 3600, inet_down_cost=0, inet_up_cost=0)]); api.credit = 6.2
        r, _ = louer(api, "--seance", "x30", "--plafond-seance", "6.5", "--credit-min", "6.5", "--sans-robots", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("crédit Vast 6.20 $ sous 6.50 $", r.stdout)
        self.assertFalse([q for q in api.requetes if q[0] == "PUT"])

    def test_le_lanceur_impose_les_robots_a_zero_apres_vars_en_plus(self):
        t = open(os.path.join(DEPOT, "pod", "x30-26b-mac.sh"), encoding="utf-8").read()
        self.assertIn('SANS_ROBOTS_ENV="ROBOTS_PLAFOND_USD=0 AUTO_QUALITE=0"', t)
        self.assertIn("${VARS_EN_PLUS:-} $SANS_ROBOTS_ENV\"", t)


class ScriptFermeture(unittest.TestCase):
    """(relecture de Sol du 21/11, point 6) pod/atelier/plafond-epinglage.sh ne ferme l'atelier que pour un verdict écrit par
    SON balayage (ligne postérieure à son départ) et quand aucun autre balayage ne tourne."""

    def jouer(self, mode):
        import subprocess
        d = tempfile.mkdtemp()
        try:
            at = os.path.join(d, "seance", "atelier")
            os.makedirs(os.path.join(at, "grilles"))
            faux = os.path.join(d, "faux_balayer.py")
            open(faux, "w").write(
                "import json, os, sys, time\n"
                "at = os.path.join(os.environ['W'], 'seance', 'atelier'); m = os.environ['MODE']\n"
                "if sys.argv[1] == 'tourner':\n"
                "    t = int(time.time()) - (10 ** 5 if m == 'ancienne' else 0)\n"
                "    open(os.path.join(at, 'resultats.jsonl'), 'a').write(json.dumps({'type': 'plafond_epingle', 't': t}) + '\\n')\n"
                "    if m == 'autre_actif':\n"
                "        open(os.path.join(at, 'balayer.pid'), 'w').write('1')\n")
            env = {**os.environ, "W": d, "SEANCE": os.path.join(d, "seance"), "VTAU": os.path.dirname(os.path.dirname(sys.executable)),
                   "BALAYER_PY": faux, "MODE": mode}
            r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "atelier", "plafond-epinglage.sh")], env=env, capture_output=True,
                               text=True, timeout=120)
            return r.returncode, os.path.exists(os.path.join(at, "FERMER"))
        finally:
            shutil.rmtree(d)

    def test_fermeture(self):
        self.assertEqual(self.jouer("neuve"), (0, True))
        self.assertEqual(self.jouer("ancienne"), (3, False))
        self.assertEqual(self.jouer("autre_actif"), (3, False))


class Regles(unittest.TestCase):
    A = {**pe.DEFAUTS, "depart": 707, "graine_recherche": 1, "graines_abab": [2, 3]}

    def test_recherche(self):
        a = self.A
        self.assertEqual(pe.prochain_debit([], a), 707)
        self.assertEqual(pe.prochain_debit([(707, T)], a), 813)
        self.assertEqual(pe.prochain_debit([(707, S)], a), 659)
        self.assertIsNone(pe.prochain_debit([(707, T), (813, S)], a))            # deux passages
        self.assertEqual(pe.prochain_debit([(707, C)], a), 707)                  # un ambigu rejoué une fois
        self.assertIsNone(pe.prochain_debit([(707, C), (707, C)], {**a, "recherche_max": 3}))
        self.assertIsNone(pe.prochain_debit([(707, x30.PLANTAGE)], a))
        a3 = {**a, "recherche_max": 3}
        self.assertEqual(pe.prochain_debit([(707, T), (813, S)], a3), round(math.sqrt(707 * 813)))
        self.assertEqual(pe.prochain_debit([(707, S), (659, T)], a3), round(math.sqrt(659 * 707)))
        self.assertEqual(pe.prochain_debit([(707, S), (659, S)], a3), round(math.sqrt(615 * 659)))
        self.assertEqual(pe.prochain_debit([(707, T), (813, T)], a3), round(813 * 1.15))

    def test_palier(self):
        self.assertEqual(pe.palier_abab([(707, T), (813, S)], self.A)[0], 707)
        self.assertEqual(pe.palier_abab([(707, S), (659, T)], self.A)[0], 659)
        self.assertEqual(pe.palier_abab([(707, S), (659, S)], self.A)[0], 615)

    def test_confirmation(self):
        ok = {"identique": True}
        self.assertTrue(pe.suite_abab([], [None, None])["continuer"])
        self.assertTrue(pe.suite_abab([S], [None, None])["continuer"])
        self.assertTrue(pe.suite_abab([S, T], [ok, None])["continuer"])
        d = pe.suite_abab([S, T, T], [ok, None])
        self.assertEqual((d["continuer"], d.get("partiel")), (True, "signal_abb"))   # A2 si le temps le permet, sinon le signal
        self.assertTrue(pe.suite_abab([T, T, T], [ok, None])["continuer"])        # A1 tient : A2 décide
        self.assertEqual(pe.suite_abab([T, T, T, S], [ok, ok])["verdict"], "confirme")
        self.assertEqual(pe.suite_abab([T, T, T, T], [ok, ok])["verdict"], "egalite")
        self.assertEqual(pe.suite_abab([S, S], [ok, None])["verdict"], "infirme")
        self.assertEqual(pe.suite_abab([T, T, S], [ok, None])["verdict"], "infirme")
        self.assertEqual(pe.suite_abab([T, C], [None, None])["verdict"], "indecis")
        self.assertEqual(pe.suite_abab([x30.PLANTAGE], [None, None])["verdict"], "indecis")
        self.assertEqual(pe.suite_abab([S, T], [{"identique": False, "raison": "x"}, None])["verdict"], "indecis")
        # la décision de x30 sur les quatre passages, toujours d'accord avec l'arrêt anticipé
        for a1 in (T, S):
            for a2 in (T, S):
                if a1 == S:
                    continue
                self.assertEqual(pe.suite_abab([a1, T, T, a2], [ok, ok])["verdict"],
                                 x30.decision_abab(list(zip(pe.ORDRE, [a1, T, T, a2])))["verdict"])
        for a2 in (T, S):   # A1 saturé : quoi que fasse A2 (tenu ou saturé), x30 dit « confirmé »
            self.assertEqual(x30.decision_abab(list(zip(pe.ORDRE, [S, T, T, a2])))["verdict"], "confirme")


class FauxBalayage:
    """Le module balayer vu par plafond_epinglage.jouer : la classe de chaque essai vient de seuil_e (E tient jusqu'à ce
    débit), de t_tient (T tient-il ?) ; resultats() relit ce qui a été écrit (la reprise)."""

    def __init__(self, d, seuil_e=750, t_tient=False, panne_e=False, pertes_e=0, reste=10 ** 6, lignes=None):
        self.W, self.SEANCE = d, os.path.join(d, "seance")
        self.AT = os.path.join(self.SEANCE, "atelier")
        os.makedirs(os.path.join(self.SEANCE, "collecte"), exist_ok=True)
        os.makedirs(self.AT, exist_ok=True)
        self.lignes, self.journal, self.services, self.joues = (lignes if lignes is not None else []), [], 0, []
        self.seuil_e, self.t_tient, self.panne_e, self.pertes_e, self.reste = seuil_e, t_tient, panne_e, pertes_e, reste
        self.cfg = None
        self.t = 10_000.0

    def dire(self, *a):
        self.journal.append(" ".join(map(str, a)))

    def ecrire(self, l):
        self.lignes.append(json.loads(json.dumps(l, default=str)))

    def resultats(self):
        return list(self.lignes)

    def arret_demande(self):
        return None

    def reste_utile_s(self):
        return self.reste() if callable(self.reste) else self.reste

    def arreter_service(self):
        pass

    def bras(self):
        return "E" if "AGENT_EPINGLER_PREFIXE" in self.cfg["ENV_EN_PLUS"] else "T"

    def servir(self, cfg):
        self.services += 1
        self.cfg = cfg
        self.svc = os.path.join(self.AT, "services", f"s{self.services}")
        self.pids = {"service-1": os.getpid(), "service-2": os.getppid()}
        for s, pid in self.pids.items():
            os.makedirs(os.path.join(self.svc, s), exist_ok=True)
            open(os.path.join(self.svc, s, "vllm.log"), "w").write(f"(EngineCore pid={pid}) INFO\n")
        json.dump({"dossier": self.svc, "instances": ["http://i1", "http://i2"], "id": "m"}, open(os.path.join(self.AT, "service.json"), "w"))
        return 0, "pret"

    def releves(self, t, acquise_t, panne=False):
        e = self.bras() == "E"
        for s, pid in self.pids.items():
            d = {"t": t, "pid": pid, "longueur": L, "epingler": e, "etat": ("arme" if panne else "epingle") if e else "compte",
                 "prefixe_sha": self.sha, "blocs_epingles": 0 if (panne or not e) else 511,
                 "blocs_par_groupe": {} if (panne or not e) else dict(x30.JONCTION_PAR_GROUPE_26B),
                 "acquisitions": int(e and not panne), "acquise_par": {"calcules": 6400, "en_vol": 0, "t": acquise_t} if e else None,
                 "liberations": 0, "vidages": 0, "erreurs": 0, "vidages_echoues": 0,
                 "pertes_jonction": self.pertes_e if e else 40, "requetes_prefixe": 1000}
            json.dump(d, open(os.path.join(self.svc, s, f"jonction-{pid}.json"), "w"))

    def chauffe(self, instances, modele, chauffe, **k):
        import time
        self.releves(time.time(), time.time() - 1, panne=self.panne_e and self.bras() == "E")
        return {"ok": True, "erreurs": [], "n": 6}

    def essai(self, gnom, cfg, debit, mode, base, suffixe="", graine=None):
        d = os.path.join(self.AT, "essais", f"{cfg['NOM']}{suffixe}")
        os.makedirs(d, exist_ok=True)
        self.joues.append((self.bras(), debit, graine, suffixe))
        t0 = self.t
        self.t += 2000
        etat = (T if debit <= self.seuil_e else S) if self.bras() == "E" else (T if self.t_tient else S)
        with gzip.open(os.path.join(d, "export.jsonl.gz"), "wt") as f:
            f.write(json.dumps({"type": "meta", "fenetre_s": [360.0, 660.0], "fenetre_mur": [t0 + 360, t0 + 660]}) + "\n")
        json.dump({"etat": etat, "palier": {"tour_p95_s": 5.0, "premier_token_p50_s": 0.2, "premier_token_p99_s": 0.9, "rates": [],
                                            "derive": {}}}, open(os.path.join(d, "essai.json"), "w"))
        json.dump({"graine": graine, "debit": debit, "source_sha": "s", "sequence": [[0, f"c{graine}", 0.0, "a"], [1, "c2", 0.5, "b"]]},
                  open(os.path.join(d, "trafic.json"), "w"))
        self.releves(t0 + 660, t0 + 100)
        return {"id": f"{cfg['NOM']}{suffixe}", "dossier": d}


class Deroule(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "rejeu"))
        with open(os.path.join(self.d, "rejeu", "conversations.jsonl"), "w") as f:
            f.write("{}\n")
            for k in range(3):
                f.write(json.dumps({"type": "appel", "conv": f"c{k}", "tour": 0, "rang": 0, "prompt_token_ids": list(range(L)) + [k] * 9}) + "\n")
        self.ancien = (je.chauffe_connue, je.carte_au_repos)
        je.carte_au_repos = lambda *a, **k: {"ok": True}
        os.environ["X30_ALTERNE_RELEVE_S"] = "0"

    def tearDown(self):
        je.chauffe_connue, je.carte_au_repos = self.ancien
        os.environ.pop("X30_ALTERNE_RELEVE_S", None)
        shutil.rmtree(self.d)

    def jouer(self, b=None, **k):
        b = b or FauxBalayage(self.d, **k)
        b.sha = x30.empreinte_prefixe_rejeu(os.path.join(self.d, "rejeu", "conversations.jsonl"), L)["sha"]
        je.chauffe_connue = b.chauffe
        r = pe.jouer("001-plafond-epinglage.yaml", grille(), b)
        ps = [l for l in b.lignes if l["type"] == "plafond_epingle_passage"]
        fin = [l for l in b.lignes if l["type"] == "plafond_epingle"][-1]
        return r, b, ps, fin

    def test_temps_illimite_707_tenu_813_sature_abab_complet(self):
        avant = os.environ.get("X30_MOTEUR_FENETRE_S")
        r, b, ps, fin = self.jouer(seuil_e=750)
        self.assertEqual(r, "fini")
        self.assertEqual(b.joues, [("E", 707, 7310311, "-pe1R"), ("E", 813, 7310311, "-pe2R"),
                                   ("T", 707, 7310521, "-pe3A"), ("E", 707, 7310521, "-pe4B"), ("E", 707, 7310522, "-pe5B"),
                                   ("T", 707, 7310522, "-pe6A")])
        self.assertTrue(all(p["controle_avant"]["ok"] and p["controle_apres"]["ok"] for p in ps), [p.get("controle_apres") for p in ps])
        self.assertEqual(fin["plafond_epingle"], {"tenu": 707, "sature_au_dessus": 813, "borne_basse": False})
        self.assertEqual((fin["abab"]["palier"], fin["abab"]["verdict"]), (707, "confirme"))
        self.assertIsNone(fin["arret"])
        self.assertEqual(b.services, 6)                                           # un service neuf par passage
        self.assertTrue(any("PLAFOND ÉPINGLÉ" in j for j in b.journal))
        # les durées : posées pendant le déroulé, rendues après
        self.assertEqual(os.environ.get("X30_MOTEUR_FENETRE_S"), avant)
        self.assertTrue(any("fenêtre" in j for j in b.journal))

    def test_attendu_le_credit_coupe_a2_signal_abb(self):
        """Le chemin attendu de la page : cinq passages, A2 refusé par le temps : « signal_abb », jamais « confirmé »."""
        n = {"k": 0}
        def reste():
            n["k"] += 1
            return 10 ** 6 if n["k"] <= 5 else 29 * 60
        r, b, ps, fin = self.jouer(seuil_e=750, reste=reste)
        self.assertEqual(r, "temps")
        self.assertEqual([x[3] for x in b.joues], ["-pe1R", "-pe2R", "-pe3A", "-pe4B", "-pe5B"])
        self.assertEqual((fin["abab"]["palier"], fin["abab"]["verdict"]), (707, "signal_abb"))
        self.assertIn("pas un A/B/B/A complet", fin["abab"]["raison"])
        self.assertIn("temps", fin["abab"]["raison"])

    def test_horloge_au_pire_b2_joue(self):
        """(seconde relecture de Sol) l'horloge simulée : 181 min de location (fin de l'atelier à 164 min), ouverture au pire
        35 min plus pilote et carte 2 min, passages de 23,6 min (le plus long mesuré) : B2 est joué, A2 refusé."""
        h = {"min": 37.0}
        b = FauxBalayage(self.d, seuil_e=750, reste=lambda: int((181 - 17 - h["min"]) * 60))
        orig = b.essai
        def essai(*a, **k):
            h["min"] += 23.6
            return orig(*a, **k)
        b.essai = essai
        r, b, ps, fin = self.jouer(b)
        self.assertEqual([x[3] for x in b.joues], ["-pe1R", "-pe2R", "-pe3A", "-pe4B", "-pe5B"])
        self.assertEqual(fin["abab"]["verdict"], "signal_abb")
        self.assertLessEqual(h["min"], 181 - 17 - 5)                              # B2 fini avant la fermeture de l'atelier

    def test_service_qui_ne_demarre_pas_ecrit_le_verdict(self):
        b = FauxBalayage(self.d)
        b.servir = lambda cfg: (8, "échec simulé")
        r, b, ps, fin = self.jouer(b)
        self.assertEqual(r, "fini")
        self.assertEqual((len(ps), ps[0]["debit"]), (1, 707))
        self.assertIn("échec simulé", fin["arret"])
        self.assertIsNone(fin["plafond_epingle"]["tenu"])

    def test_707_sature_659_sature_abab_au_palier_du_criblage(self):
        r, b, ps, fin = self.jouer(seuil_e=640, t_tient=True)
        self.assertEqual([x[1] for x in b.joues], [707, 659, 615, 615, 615, 615])  # A1 tient : A2 joué (temps illimité ici)
        self.assertEqual(fin["abab"]["verdict"], "egalite")

    def test_un_b_sature_infirme_et_arrete(self):
        r, b, ps, fin = self.jouer(seuil_e=700)   # 707 et 659 : 659 tient, puis... B à 659 tient ; on force l'échec
        self.assertEqual(fin["plafond_epingle"]["tenu"], 659)
        b2 = FauxBalayage(tempfile.mkdtemp(dir=self.d), seuil_e=700)
        orig = b2.essai
        def essai(gnom, cfg, debit, mode, base, suffixe="", graine=None):
            l = orig(gnom, cfg, debit, mode, base, suffixe, graine)
            if suffixe == "-pe4B":
                json.dump({"etat": S, "palier": {}}, open(os.path.join(l["dossier"], "essai.json"), "w"))
            return l
        b2.essai = essai
        os.makedirs(os.path.join(b2.W, "rejeu"))
        shutil.copy(os.path.join(self.d, "rejeu", "conversations.jsonl"), os.path.join(b2.W, "rejeu"))
        r, b2, ps, fin = self.jouer(b2)
        self.assertEqual(len(b2.joues), 4)
        self.assertEqual(fin["abab"]["verdict"], "infirme")

    def test_panne_du_crochet_arrete_tout(self):
        r, b, ps, fin = self.jouer(panne_e=True)
        self.assertEqual(len(ps), 1)
        self.assertNotIn("id", ps[0])                                               # l'essai n'est pas joué
        self.assertIn("contrôle de la jonction raté", fin["arret"])
        self.assertIsNone(fin["abab"]["verdict"])

    def test_pertes_de_jonction_en_e_arretent_tout(self):
        r, b, ps, fin = self.jouer(pertes_e=50)   # 5 % des requêtes au préfixe
        self.assertEqual(len(ps), 1)
        self.assertIn("épinglage non tenu", fin["arret"])
        # (Sol, point 2) le passage tenu mais invalidé ne borne pas le plafond
        self.assertEqual(ps[0]["mesures"]["etat"], T)
        self.assertIsNone(fin["plafond_epingle"]["tenu"])
        self.assertFalse(fin["recherche"][0]["valide"])

    def test_temps_puis_reprise(self):
        n = {"k": 0}
        def reste():
            n["k"] += 1
            return 10 ** 6 if n["k"] <= 2 else 60          # deux passages, puis plus le temps
        r, b, ps, fin = self.jouer(reste=reste)
        self.assertEqual(r, "temps")
        self.assertEqual(len(ps), 2)
        self.assertTrue(fin["arret"].startswith("temps"))
        self.assertIn("fermeture comprise", fin["arret"])
        # la reprise : les deux passages relus, la suite jouée depuis le troisième
        b2 = FauxBalayage(self.d, lignes=b.lignes)
        r, b2, ps, fin = self.jouer(b2)
        self.assertEqual(r, "fini")
        self.assertEqual([x[3] for x in b2.joues], ["-pe3A", "-pe4B", "-pe5B", "-pe6A"])
        self.assertEqual(fin["abab"]["verdict"], "confirme")

    def test_balayer_joue_la_grille_et_la_close(self):
        b = balayer()
        self.assertIn("plafond_epingle", b.CHAMPS_GRILLE)
        f = os.path.join(self.d, "melange.yaml")
        open(f, "w").write(open(GRILLE, encoding="utf-8").read() + "alterne: {temoin: pe-temoin, epingle: pe-epingle, debit: 615, graine: 1}\n")
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(f)
        self.assertTrue(x30.est_abab({"id": "pe-temoin-01-707-pe3A"}))
        self.assertTrue(x30.est_abab({"id": "pe-epingle-01-707-pe1R"}))    # hors du tableau ordinaire (Sol, point 2)


if __name__ == "__main__":
    unittest.main()
