"""L'essai alterné de la jonction (charge/jonction_essai.py) : validation de la grille, règles d'arrêt, chauffe connue,
carte au repos, vidage sans remise à zéro après un drainage expiré, et le déroulé T E E T (+ T E) contre un faux balayage."""
import copy
import gzip
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest

from charge import jonction_essai as je
from charge import x30

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRILLE = os.path.join(DEPOT, "pod", "atelier", "grilles", "epinglage-jonction.yaml")
L = 6112


def grille():
    sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
    import balayer
    return balayer.charger_grille(GRILLE)


class Validation(unittest.TestCase):
    def test_la_grille_se_charge(self):
        g = grille()
        a = je.valider_alterne(g)
        self.assertEqual((a["ordre"], a["suite"], a["debit"], a["graine"]), (["T", "E", "E", "T"], ["T", "E"], 615, 7310311))

    def test_refus(self):
        g = grille()
        cas = []
        g1 = copy.deepcopy(g); g1["alterne"]["ordre"] = ["T", "E", "T", "E"]; cas.append(g1)
        g2 = copy.deepcopy(g); g2["configs"][1]["MNS"] = 48; cas.append(g2)                     # autre chose que la jonction
        g3 = copy.deepcopy(g); g3["configs"][0]["ENV_EN_PLUS"] = "VLLM_USE_V2_MODEL_RUNNER=0 AGENT_EPINGLER_PREFIXE=6112"; cas.append(g3)
        g4 = copy.deepcopy(g); g4["configs"][1]["ENV_EN_PLUS"] = "VLLM_USE_V2_MODEL_RUNNER=0 AGENT_EPINGLER_PREFIXE=6080"; cas.append(g4)
        g5 = copy.deepcopy(g); g5["alterne"]["epingle"] = "inconnue"; cas.append(g5)
        g6 = copy.deepcopy(g); g6["alterne"]["inconnu"] = 1; cas.append(g6)
        for k, gx in enumerate(cas):
            with self.assertRaises(x30.ErreurConfig, msg=k):
                je.valider_alterne(gx)


def passage(bras, chute, ok=True, pertes=0, n=100):
    return {"bras": bras, "id": f"x-{bras}", "controle_avant": {"ok": True}, "mesures": {"temps_en_chute_fenetre_s": chute},
            "controle_apres": {"ok": ok, "pertes": pertes, "requetes_prefixe": n, "raisons": [] if ok else ["panne"]}}


class Decision(unittest.TestCase):
    A = {**je.DEFAUTS, "temoin": "t", "epingle": "e", "debit": 615, "graine": 1}

    def test_arret_sans_falaise_temoin(self):
        d = je.decision([passage("T", 0.0)], self.A)
        self.assertFalse(d["continuer"])
        self.assertTrue(je.decision([passage("T", 0.0, pertes=3)], self.A)["continuer"])   # des pertes : falaise

    def test_arret_sur_panne(self):
        self.assertFalse(je.decision([passage("T", 30), passage("E", 0, ok=False)], self.A)["continuer"])

    def test_suite_seulement_si_observable(self):
        bons = [passage("T", 30), passage("E", 2), passage("E", 0), passage("T", 25)]
        self.assertTrue(je.decision(bons, self.A)["continuer"])
        trop = [passage("T", 30), passage("E", 2, pertes=5), passage("E", 0), passage("T", 25)]
        self.assertFalse(je.decision(trop, self.A)["continuer"])
        self.assertFalse(je.decision(bons + [passage("T", 20), passage("E", 1)], self.A)["continuer"])   # fini

    def test_bilan_exploratoire(self):
        b = je.bilan([passage("T", 30), passage("E", 2), passage("E", 0), passage("T", 25)])
        self.assertEqual((b["gains"], len(b["paires"]), b["p_signes_unilateral"]), (2, 2, 0.25))
        self.assertIn("exploratoire", b["nature"])


class Outils(unittest.TestCase):
    def test_moteurs_attendus(self):
        d = tempfile.mkdtemp()
        try:
            for k, pid in ((1, 111), (2, 222)):
                os.makedirs(os.path.join(d, f"service-{k}"))
                open(os.path.join(d, f"service-{k}", "vllm.log"), "w").write(
                    f"(EngineCore pid=9{k}) INFO ancien\n(APIServer pid=5) x\n(EngineCore pid={pid}) INFO kv cache\n")
            self.assertEqual(je.moteurs_attendus(d), {"service-1": 111, "service-2": 222})
        finally:
            shutil.rmtree(d)

    def test_chauffe_connue(self):
        vus = []

        def poster(url, corps, delai):
            vus.append((url, corps["prompt"][0]))
            return {"choices": [{"text": "x"}]}
        ch = [{"prompt_token_ids": [1, 2]}, {"prompt_token_ids": [3, 4]}]
        r = je.chauffe_connue(["http://a", "http://b"], "m", ch, poster=poster)
        self.assertTrue(r["ok"])
        self.assertEqual(vus, [("http://a/v1/completions", 1), ("http://a/v1/completions", 3), ("http://a/v1/completions", 1),
                               ("http://b/v1/completions", 1), ("http://b/v1/completions", 3), ("http://b/v1/completions", 1)])
        r = je.chauffe_connue(["http://a"], "m", ch, poster=lambda *a: (_ for _ in ()).throw(OSError("refusé")))
        self.assertFalse(r["ok"])

    def test_carte_au_repos(self):
        lectures = iter(["100, 78\n", "100, 72\n", "100, 69\n"])
        r = je.carte_au_repos(sortie=lambda: next(lectures), dormir=lambda s: None)
        self.assertTrue(r["ok"])
        self.assertFalse(je.carte_au_repos(sortie=lambda: "30000, 40\n", dormir=lambda s: None)["ok"])
        self.assertFalse(je.carte_au_repos(sortie=lambda: "100, 90\n", dormir=lambda s: None, attendre_s=0)["ok"])


class _Faux(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(b'vllm:num_requests_running{engine="0"} 3\nvllm:num_requests_waiting{engine="0"} 0\n')

    def do_POST(self):
        self.server.posts += 1
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"success": true}')


class VidageDrainageExpire(unittest.TestCase):
    def test_pas_de_remise_a_zero_apres_l_expiration(self):
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Faux)
        s.posts = 0
        threading.Thread(target=s.serve_forever, daemon=True).start()
        u = f"http://127.0.0.1:{s.server_address[1]}"
        try:
            r = x30.vider_cache([u], drainage_max_s=1.5, pause_s=0.05)
        finally:
            s.shutdown()
        self.assertFalse(r["ok"])
        self.assertEqual(s.posts, 0)
        self.assertIn("non tentée", r["instances"][u]["raison"])


class FauxBalayage:
    """Le module balayer vu par jonction_essai.jouer : servir, essai, arrêt, journal, écriture, temps."""

    def __init__(self, d, falaise_t=True, panne_e=False):
        self.W, self.SEANCE = d, os.path.join(d, "seance")
        self.AT = os.path.join(self.SEANCE, "atelier")
        os.makedirs(os.path.join(self.SEANCE, "collecte"), exist_ok=True)
        os.makedirs(self.AT, exist_ok=True)
        self.lignes, self.journal, self.services = [], [], 0
        self.falaise_t, self.panne_e = falaise_t, panne_e
        self.cfg = None
        self.t = 10_000.0

    def dire(self, *a):
        self.journal.append(" ".join(map(str, a)))

    def ecrire(self, l):
        self.lignes.append(l)

    def arret_demande(self):
        return None

    def reste_utile_s(self):
        return 10 ** 6

    def arreter_service(self):
        pass

    def bras(self):
        return "E" if "AGENT_EPINGLER_PREFIXE" in self.cfg["ENV_EN_PLUS"] else "T"

    def servir(self, cfg):
        self.services += 1
        self.cfg = cfg
        self.svc = os.path.join(self.AT, "services", f"s{self.services}")
        self.pids = {"service-1": os.getpid(), "service-2": os.getppid()}
        for k, (s, pid) in enumerate(self.pids.items(), start=1):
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
                 "pertes_jonction": (40 if self.falaise_t else 0) if not e else 0, "requetes_prefixe": 1000}
            json.dump(d, open(os.path.join(self.svc, s, f"jonction-{pid}.json"), "w"))

    def chauffe(self, instances, modele, chauffe, **k):
        import time
        self.releves(time.time(), time.time() - 1, panne=self.panne_e and self.bras() == "E")
        return {"ok": True, "erreurs": [], "n": 6}

    def essai(self, gnom, cfg, debit, mode, base, suffixe="", graine=None):
        d = os.path.join(self.AT, "essais", f"{cfg['NOM']}{suffixe}")
        os.makedirs(d, exist_ok=True)
        t0 = self.t
        self.t += 2000
        with gzip.open(os.path.join(d, "export.jsonl.gz"), "wt") as f:
            f.write(json.dumps({"type": "meta", "fenetre_s": [360.0, 660.0], "fenetre_mur": [t0 + 360, t0 + 660]}) + "\n")
            f.write(json.dumps({"type": "appel", "envoi": 400.0, "statut": "annule"}) + "\n")
        json.dump({"etat": "tenu", "palier": {"tour_p95_s": 5.0, "premier_token_p50_s": 0.2, "premier_token_p99_s": 0.9, "rates": [],
                                              "derive": {}}}, open(os.path.join(d, "essai.json"), "w"))
        # le compteur de l'hôte : une chute de 20 s dans la fenêtre pour le témoin (si falaise), rien pour l'épinglé
        cumul = 0
        with open(os.path.join(self.SEANCE, "collecte", "instances.jsonl"), "a") as f:
            for k in range(0, 700, 2):
                taux = 60_000 if (self.bras() == "T" and self.falaise_t and 450 <= k < 470) else 2_000
                cumul += 2 * taux
                for i in (1, 2):
                    f.write(json.dumps({"t": t0 + k, "i": i, "g": {"hote_trouves": cumul if i == 1 else k, "en_attente": 1}}) + "\n")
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

    def jouer(self, **k):
        b = FauxBalayage(self.d, **k)
        b.sha = x30.empreinte_prefixe_rejeu(os.path.join(self.d, "rejeu", "conversations.jsonl"), L)["sha"]
        je.chauffe_connue = b.chauffe
        r = je.jouer("epinglage-jonction", grille(), b)
        return r, b, [l for l in b.lignes if l["type"] == "alterne_passage"], [l for l in b.lignes if l["type"] == "alterne"][-1]

    def test_six_passages_quand_le_mecanisme_est_observable(self):
        r, b, ps, fin = self.jouer()
        self.assertEqual(r, "fini")
        self.assertEqual([p["bras"] for p in ps], ["T", "E", "E", "T", "T", "E"])
        self.assertTrue(all(p["controle_avant"]["ok"] and p["controle_apres"]["ok"] for p in ps), [p["controle_apres"] for p in ps])
        t1 = ps[0]["mesures"]
        self.assertGreater(t1["temps_en_chute_fenetre_s"], 15)
        self.assertEqual(t1["expirations"]["appels_annules"], 1)
        self.assertEqual((t1["premier_token_p99_s"], t1["stable"]), (0.9, True))
        self.assertEqual(fin["bilan"]["gains"], 3)

    def test_arret_si_le_temoin_n_a_pas_de_falaise(self):
        r, b, ps, fin = self.jouer(falaise_t=False)
        self.assertEqual(len(ps), 1)
        self.assertIn("falaise", fin["arret"])

    def test_arret_si_le_crochet_tombe_en_panne(self):
        r, b, ps, fin = self.jouer(panne_e=True)
        self.assertEqual([p["bras"] for p in ps], ["T", "E"])
        self.assertNotIn("id", ps[1])                          # l'essai E n'est pas joué
        self.assertIn("contrôle", fin["arret"])


if __name__ == "__main__":
    unittest.main()
