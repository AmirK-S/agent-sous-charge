"""Tests de la location 1 du plan du 22/11 (SFT de LFM2 ; page : pod/page-depense-sft-lfm2.md) : la clé SUFFIX_K et le
candidat entraîné LFM2 (charge/x30.py), « palier_dessus » (charge.x30.suivant_decisif, pod/atelier/balayer.py), les grilles
et la configuration de qualité, la porte de poursuite et le bilan (charge/sft_lfm2.py), les scripts (syntaxe, refus du Mac).
L'entraînement lui-même : outils/test_sft_lfm2_torch.py (torch, venv de vLLM du Mac)."""
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import unittest

from charge import sft_lfm2 as sl
from charge import x30

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
G_C = os.path.join(DEPOT, "pod", "atelier", "grilles", "sft-lfm2-controle.yaml")
G_V = os.path.join(DEPOT, "pod", "atelier", "grilles", "sft-lfm2-vitesse.yaml")
CQ = os.path.join(DEPOT, "pod", "atelier", "configs", "qualite-lfm2-sft.env")
LFM2 = {"NOM": "x", "MODELE": "lfm2-8b-a1b", "N_INSTANCES": 3, "MPS": 1, "POIDS": "bf16", "MTP_K": 0, "RETENTION": 0,
        "HOTE_GIO_TOTAL": 0, "MNS": 96, "GRAPHES_MAX": 512, "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0"}


def balayer():
    import sys
    sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
    spec = importlib.util.spec_from_file_location("balayer_sft", os.path.join(DEPOT, "pod", "atelier", "balayer.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class TestSuffix(unittest.TestCase):
    def test_arguments(self):
        a = x30.args_instance(dict(LFM2, SUFFIX_K=4))
        i = a.index("--speculative-config")
        self.assertEqual(json.loads(a[i + 1]), {"method": "suffix", "num_speculative_tokens": 4})
        self.assertIn("--per-request-spec-decode-metrics", a)
        b = x30.args_instance(dict(LFM2))
        self.assertNotIn("--speculative-config", b)
        self.assertNotIn("--per-request-spec-decode-metrics", b)

    def test_refus(self):
        for c in (dict(LFM2, SUFFIX_K=7), {"NOM": "g", "SUFFIX_K": 4, "MTP_K": 0}, {"NOM": "g", "SUFFIX_K": 4}):
            with self.assertRaises(x30.ErreurConfig):
                x30.valider(c)

    def test_empreintes_d_avant_inchangees(self):
        # les empreintes des essais du 21/11 (resultats.jsonl de lfm2-instances-20261121-2129) : SUFFIX_K à 0 hors empreinte
        self.assertEqual(x30.empreinte(dict(LFM2)), "a570e063615f")
        self.assertEqual(x30.empreinte({"NOM": "r", "N_INSTANCES": 2, "MPS": 1, "POIDS": "fp8", "MTP_K": 3,
                                        "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0"}), "d3d644180560")
        self.assertNotEqual(x30.empreinte(dict(LFM2, SUFFIX_K=4)), x30.empreinte(dict(LFM2)))

    def test_prerequis_suffix(self):
        with tempfile.TemporaryDirectory() as et:
            open(os.path.join(et, "candidat-lfm2-8b-a1b.fait"), "w").close()
            c = x30.valider(dict(LFM2, SUFFIX_K=4))
            self.assertEqual(x30.prerequis(c, et)[0], "attendre")
            open(os.path.join(et, "suffix.incompatible"), "w").write("greffon")
            self.assertEqual(x30.prerequis(c, et)[0], "refuse")
            os.remove(os.path.join(et, "suffix.incompatible"))
            open(os.path.join(et, "suffix.fait"), "w").close()
            self.assertEqual(x30.prerequis(c, et)[0], "pret")
            self.assertEqual(x30.prerequis(x30.valider(dict(LFM2)), et)[0], "pret")


class TestCandidatEntraine(unittest.TestCase):
    def test_chemins_et_place(self):
        c = x30.valider(dict(LFM2, MODELE="lfm2-8b-a1b-sft"))
        self.assertEqual(x30.snapshot_candidat("lfm2-8b-a1b-sft", "/workspace/hf"), "/workspace/lfm2-8b-a1b-sft")
        self.assertEqual(x30.dossier_rejeu(c, "/workspace"), "/workspace/rejeu-lfm2-8b-a1b")
        self.assertIs(x30.mesure_place(c), x30.PLACE_MESUREE["lfm2-8b-a1b"])
        self.assertTrue(x30.place_memoire(c)["tient"])
        self.assertEqual(x30.CANDIDATS["lfm2-8b-a1b-sft"]["gabarit_sha256"], x30.CANDIDATS["lfm2-8b-a1b"]["gabarit_sha256"])
        self.assertIn("lfm2", "lfm2-8b-a1b-sft")   # le nom servi : charge.lfm2.preparer_pour prépare comme le corpus

    def test_prerequis_jamais_attendu(self):
        with tempfile.TemporaryDirectory() as et:
            open(os.path.join(et, "candidats.liste"), "w").write("lfm2-8b-a1b\n")
            c = x30.valider(dict(LFM2, MODELE="lfm2-8b-a1b-sft"))
            self.assertEqual(x30.prerequis(c, et)[0], "refuse")
            open(os.path.join(et, "candidat-lfm2-8b-a1b-sft.fait"), "w").close()
            self.assertEqual(x30.prerequis(c, et)[0], "pret")


class TestPalierDessus(unittest.TestCase):
    def test_regle(self):
        s = x30.suivant_decisif
        self.assertEqual(s([], 963, True), 963)
        self.assertEqual(s([(963, "tenu")], 963, True), 1107)
        self.assertIsNone(s([(963, "tenu")], 963, False))
        self.assertIsNone(s([(963, "sature")], 963, True))
        self.assertEqual(s([(963, x30.CHAUFFE)], 963, True), 963)
        self.assertEqual(s([(963, "tenu"), (1107, x30.INTERROMPUE)], 963, True), 1107)
        self.assertIsNone(s([(963, "tenu"), (1107, x30.INTERROMPUE), (1107, x30.INTERROMPUE)], 963, True))
        self.assertIsNone(s([(963, "tenu"), (1107, "tenu")], 963, True))
        self.assertIsNone(s([(963, "tenu"), (1107, "sature")], 963, True))
        self.assertIsNone(s([(963, x30.CHAUFFE), (963, x30.CHAUFFE)], 963, True))

    def test_grilles(self):
        b = balayer()
        gc, gv = b.charger_grille(G_C), b.charger_grille(G_V)
        self.assertEqual([c["NOM"] for c in gc["configs"]], ["s2-lfm2-x3-brut", "s2-lfm2-x3-suffix4"])
        self.assertEqual([c.get("SUFFIX_K", 0) for c in gc["configs"]], [0, 4])
        self.assertTrue(all(c["decisif"] and c["depart"] == 963 and not c.get("palier_dessus") for c in gc["configs"]))
        self.assertTrue(all(c["decisif"] and c["palier_dessus"] and c["MODELE"] == "lfm2-8b-a1b-sft" for c in gv["configs"]))
        self.assertEqual([c.get("SUFFIX_K", 0) for c in gv["configs"]], [0, 4])
        # le témoin de la phase 2 = le service de l'essai LFM2 du 21/11 (même empreinte : comparable)
        self.assertEqual(x30.empreinte({k: v for k, v in gc["configs"][0].items() if k in x30.CLES}), "a570e063615f")
        self.assertNotIn("temoin", gc)
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
            f.write("nom: t\nmode: moteur\nconfigs:\n  - {NOM: a, MODELE: lfm2-8b-a1b, MTP_K: 0, RETENTION: 0, HOTE_GIO_TOTAL: 0, POIDS: bf16, depart: 963, palier_dessus: true}\n")
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(f.name)
        os.remove(f.name)

    def test_grille_de_vitesse_sans_suffix(self):
        """(relance du 22/11) sft-lfm2-vitesse-brut.yaml : la seule configuration sans spéculation de la grille d'origine,
        à l'identique (même empreinte), choisie par SFT_SANS_SUFFIX=1 ; la grille d'origine inchangée par défaut."""
        b = balayer()
        gv = b.charger_grille(G_V)
        gb = b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "sft-lfm2-vitesse-brut.yaml"))
        self.assertEqual([c["NOM"] for c in gb["configs"]], ["s5-lfm2-sft-x3"])
        self.assertEqual(gb["configs"][0].get("SUFFIX_K", 0), 0)
        cle = lambda c: x30.empreinte({k: v for k, v in c.items() if k in x30.CLES})
        self.assertEqual(cle(gb["configs"][0]), cle(gv["configs"][0]))
        self.assertEqual(gb["configs"][0], gv["configs"][0])          # la configuration entière, à l'identique
        self.assertTrue(gb["configs"][0]["palier_dessus"] and gb["configs"][0]["depart"] == 963)
        self.assertTrue(os.path.exists(os.path.join(DEPOT, "pod", "atelier", "grilles", "sft-lfm2-vitesse-brut.yaml")))
        m = open(os.path.join(DEPOT, "pod", "atelier", "sft-lfm2.sh")).read()
        self.assertIn('SANS_SUFFIX="${SFT_SANS_SUFFIX:-0}"', m)
        self.assertIn("sft-lfm2-vitesse-brut.yaml", m)
        self.assertIn('non demandé (SFT_SANS_SUFFIX=1', m)
        mac = open(os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh")).read()
        self.assertIn('SFT_SANS_SUFFIX="${SFT_SANS_SUFFIX:-0}"', mac)
        self.assertIn("SFT_SANS_SUFFIX=$SFT_SANS_SUFFIX", mac)
        with tempfile.TemporaryDirectory() as t:
            c = os.path.join(t, "corpus.jsonl"); open(c, "w").write("{}\n")
            r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh"), "--a-sec", t], capture_output=True, text=True,
                               env=dict(os.environ, CORPUS_LFM2=c, SFT_SANS_SUFFIX="2"), timeout=60)
            self.assertEqual(r.returncode, 3)
            self.assertIn("SFT_SANS_SUFFIX vaut 0 ou 1", r.stderr)

    def test_configuration_de_qualite(self):
        c = x30.lire_config(CQ)
        a = x30.args_instance(c)
        self.assertEqual(c["MODELE"], "lfm2-8b-a1b-sft")
        self.assertEqual(a[a.index("--tool-call-parser") + 1], x30.CANDIDATS["lfm2-8b-a1b"]["tool_parser"])
        self.assertIn("--enable-auto-tool-choice", a)
        self.assertNotIn("--speculative-config", a)
        self.assertTrue(x30.place_memoire(c)["tient"])


def calme(d, n, reussies, finies=None):
    os.makedirs(d, exist_ok=True)
    finies = n if finies is None else finies
    with open(os.path.join(d, "journal.jsonl"), "w") as f:
        for i in range(n):
            f.write(json.dumps({"type": "conversation", "conv": f"S1-t#{i}", "scenario": "S1", "reussie": i < reussies,
                                "resultat": "finie" if i < finies else "panne"}) + "\n")


class TestPorte(unittest.TestCase):
    def test_porte_de_poursuite(self):
        with tempfile.TemporaryDirectory() as t:
            calme(t, 360, 310); self.assertEqual(sl.porte_qualite(t)["verdict"], "passe")
            calme(t, 360, 309); self.assertEqual(sl.porte_qualite(t)["verdict"], "echoue")
            calme(t, 359, 359); self.assertEqual(sl.porte_qualite(t)["verdict"], "invalide")
            calme(t, 360, 330, finies=340); self.assertEqual(sl.porte_qualite(t)["verdict"], "invalide")
        self.assertEqual((sl.SEUIL_QUALITE, sl.ATTENDUS_QUALITE), (310, 360))
        self.assertEqual(sl.porte_qualite("/inexistant")["verdict"], "invalide")

    def test_dossier_et_bilan(self):
        with tempfile.TemporaryDirectory() as at:
            q = os.path.join(at, "qualite", "abc"); os.makedirs(q)
            json.dump({"nom": "q-lfm2-sft"}, open(os.path.join(q, "cle.json"), "w"))
            self.assertEqual(sl.dossier_qualite(at, "q-lfm2-sft"), q)
            self.assertIsNone(sl.dossier_qualite(at, "autre"))
            e = os.path.join(at, "essais", "s2-02"); os.makedirs(e)

            def ecrire(nom, b, p, ac, ge, lues="3/3", rf=0):
                open(os.path.join(e, f"metrics-fenetre-0-{nom}.prom"), "w").write(
                    f'vllm:spec_decode_num_drafts_total{{engine="0"}} {b}\nvllm:spec_decode_num_draft_tokens_total{{engine="0"}} {p}\n'
                    f'vllm:spec_decode_num_accepted_tokens_total{{engine="0"}} {ac}\nvllm:generation_tokens_total{{engine="0"}} {ge}\n'
                    f'vllm:request_success_total{{engine="0",finished_reason="stop"}} {rf}\n'
                    + (f"# routeur instances lues {lues}\n" if lues else ""))
            # 1 000 brouillons, 2 000 acceptés, 4 000 jetons générés, aucune requête finie : 2 000 pas, la moitié avec brouillon
            ecrire("debut", 100, 400, 200, 400); ecrire("fin", 1100, 4400, 2200, 4400)
            s = sl.spec_fenetre(e, 4)
            self.assertEqual((s["acceptation"], s["jetons_par_pas_avec_brouillon"], s["jetons_par_pas_tous"], s["part_pas_avec_brouillon"]),
                             (0.5, 3.0, [2.0, 2.0], [0.5, 0.5]))
            # 100 requêtes finies : la coupe aux jetons d'arrêt a pu retirer jusqu'à 4 acceptés chacune (pas de 2 000 à 2 400)
            ecrire("fin", 1100, 4400, 2200, 4400, rf=100)
            s = sl.spec_fenetre(e, 4)
            self.assertEqual((s["jetons_par_pas_tous"], s["part_pas_avec_brouillon"]), ([1.666, 2.0], [0.416, 0.5]))
            # le cas de Sol (deuxième relecture) : 100 pas ordinaires, puis un pas avec 4 acceptés dont 2 gardés après l'arrêt :
            # 101 pas réels, 103 jetons émis (1,020) ; l'encadrement le contient
            ecrire("debut", 0, 0, 0, 0); ecrire("fin", 1, 4, 4, 103, rf=1)
            t_ = sl.spec_fenetre(e, 4)["jetons_par_pas_tous"]
            self.assertTrue(t_[0] <= 103 / 101 <= t_[1], t_)
            ecrire("debut", 100, 400, 200, 400)
            ecrire("fin", 1100, 4400, 2200, 4400, lues="2/3")
            self.assertIn("invalide", sl.spec_fenetre(e))
            ecrire("fin", 1100, 4400, 2200, 4400, lues=None)
            self.assertIn("invalide", sl.spec_fenetre(e))
            ecrire("fin", 50, 200, 100, 4400)   # un compteur recule : instance redémarrée
            self.assertIn("invalide", sl.spec_fenetre(e))
            ecrire("debut", 100, 400, 200, 400); ecrire("fin", 1100, 4400, 2200, 4400)
            with open(os.path.join(at, "resultats.jsonl"), "w") as f:
                f.write(json.dumps({"type": "essai", "config": "s2-lfm2-x3-suffix4", "debit": 963, "etat": "tenu", "dossier": e,
                                    "tour_p95_s": 4.1, "premier_token_p99_s": 0.4, "tokens_emis_par_pas": 60}) + "\n")
            b = sl.bilan(at, G_C)
            self.assertEqual(b[0]["etat"], "non jouée")
            s = b[1]["essais"][0]["spec_fenetre"]
            self.assertEqual((s["acceptation"], s["jetons_par_pas_tous"]), (0.5, [2.0, 2.0]))
            self.assertTrue(any("2.0 à 2.0 jetons par pas (tous les pas, encadré), 3.0 par pas avec brouillon" in l for l in sl.lignes_bilan(b)))


class TestRouteurInstanceEnErreur(unittest.TestCase):
    """(deuxième relecture de Sol) une instance qui répond 500 à /metrics ne compte pas comme lue."""
    def test_reponse_500(self):
        import http.server
        import socket
        import sys
        import threading
        import time
        import urllib.request

        def port_libre():
            s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

        class Panne(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(500); self.end_headers(); self.wfile.write(b"vllm:faux 1\n")

            def log_message(self, *a):
                pass
        pp, pa, pr = port_libre(), port_libre(), port_libre()
        srv = http.server.HTTPServer(("127.0.0.1", pp), Panne)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        env = dict(os.environ, PYTHONPATH=DEPOT)
        agent = subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(pa), "--vitesse", "20"], cwd=DEPOT, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rt = subprocess.Popen([sys.executable, "-m", "charge.routeur", "--port", str(pr), "--amont", f"http://127.0.0.1:{pa},http://127.0.0.1:{pp}"],
                              cwd=DEPOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            m = ""
            for _ in range(150):
                try:
                    m = urllib.request.urlopen(f"http://127.0.0.1:{pr}/metrics", timeout=2).read().decode()
                    if "vllm:num_requests_running" in m:
                        break
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.1)
            self.assertIn("# routeur instances lues 1/2", m)
        finally:
            for p in (agent, rt):
                p.terminate(); p.wait(10)
            srv.shutdown()


class TestEtatVast(unittest.TestCase):
    """(troisième relecture de Sol) « absente » seulement sur une preuve : liste v1 lue et instance absente."""
    def test_absente_seulement_sur_preuve(self):
        spec = importlib.util.spec_from_file_location("loueur_outils_sft", os.path.join(DEPOT, "pod", "loueur_outils.py"))
        lo = importlib.util.module_from_spec(spec); spec.loader.exec_module(lo)
        lo.cle_vast = lambda: "x"
        for liste, attendu in (((500, {}), "illisible"), ((200, {"instances": "?"}), "illisible"), ((200, {}), "illisible"),
                               ((200, {"instances": [{"id": 7}]}), "illisible"), ((200, {"instances": [{}]}), "illisible"),
                               ((200, {"instances": [{"id": None}]}), "illisible"), ((200, {"instances": [{"id": True}]}), "illisible"),
                               ((200, {"instances": [{"id": 8}, {"id": "9"}]}), "absente"), ((200, {"instances": []}), "absente")):
            rep = [(200, {"instances": []}), liste]
            lo.requete = lambda *a, **k: rep.pop(0)
            self.assertEqual(lo.etat_vast("7")["etat"], attendu, liste)
        # (troisième passe de Sol du 23/11, P0) un 404 seul ne prouve plus rien : la liste v1 doit le confirmer
        for liste, attendu in (((200, {"instances": [{"id": 8}]}), "absente"), ((500, {}), "illisible"),
                               ((200, {"instances": [{"id": 7}]}), "illisible")):
            rep = [(404, {}), liste]
            lo.requete = lambda *a, **k: rep.pop(0)
            self.assertEqual(lo.etat_vast("7")["etat"], attendu, liste)


class TestScripts(unittest.TestCase):
    def test_syntaxe(self):
        for f in ("pod/atelier/sft-lfm2.sh", "pod/sft-lfm2-mac.sh", "pod/sft-lfm2-a-sec.sh", "pod/atelier/a-sec-sft-lfm2.sh", "pod/x30-26b-mac.sh"):
            r = subprocess.run(["bash", "-n", os.path.join(DEPOT, f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f + r.stderr)

    def test_lanceur_refuse_un_autre_corpus(self):
        with tempfile.TemporaryDirectory() as t:
            c = os.path.join(t, "corpus.jsonl"); open(c, "w").write("{}\n")
            r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh"), "--a-sec", t], capture_output=True, text=True,
                               env=dict(os.environ, CORPUS_LFM2=c), timeout=60)
            self.assertEqual(r.returncode, 3)
            self.assertIn("sha256", r.stderr)
            self.assertFalse(os.path.exists(c + ".zst"))
            self.assertFalse(os.path.exists(c + ".xz"))

    def test_sans_controle_par_defaut_joue(self):
        s = open(os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh")).read()
        self.assertIn('SFT_SANS_CONTROLE="${SFT_SANS_CONTROLE:-0}"', s)
        self.assertIn("SFT_SANS_CONTROLE=$SFT_SANS_CONTROLE", s)
        m = open(os.path.join(DEPOT, "pod", "atelier", "sft-lfm2.sh")).read()
        self.assertIn('if [ "${SFT_SANS_CONTROLE:-0}" = 1 ]; then', m)
        with tempfile.TemporaryDirectory() as t:
            c = os.path.join(t, "corpus.jsonl"); open(c, "w").write("{}\n")
            r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh"), "--a-sec", t], capture_output=True, text=True,
                               env=dict(os.environ, CORPUS_LFM2=c, SFT_SANS_CONTROLE="oui"), timeout=60)
            self.assertEqual(r.returncode, 3)
            self.assertIn("SFT_SANS_CONTROLE vaut 0 ou 1", r.stderr)


# (incident du 22/11, location 1 : « zstd: command not found ») les binaires absents de l'image (docker/Dockerfile)
HORS_IMAGE = ("zstd", "unzstd", "zstdcat", "zstdmt", "pzstd", "xz", "unxz", "xzcat", "xzdec", "unlzma", "lzcat",   # « lzma » : aussi le module de Python
              "pigz", "jq", "bc", "wget", "pv", "parallel", "gawk")


def scripts_machine():
    """Les scripts qui tournent sur la machine (pas les répétitions à sec ni les lanceurs du Mac)."""
    import glob as g
    f = [os.path.join(DEPOT, "pod", "x30-26b.sh"), os.path.join(DEPOT, "pod", "seance-commune.sh")]
    f += [x for x in sorted(g.glob(os.path.join(DEPOT, "pod", "atelier", "*.sh"))) if not os.path.basename(x).startswith("a-sec")]
    f += sorted(g.glob(os.path.join(DEPOT, "charge", "pod", "*.sh")))
    return [x for x in f if os.path.exists(x)]


class TestVarianteDuServeurDeQualite(unittest.TestCase):
    """(relance du 22/11) la qualité au calme de l'atelier parle à un serveur MCP de la même variante que son client."""

    def outils(self, rigueur):
        from mcp_banque.banque.outils import PRECISIONS_RIGUEUR
        (o, a), p = next(iter(PRECISIONS_RIGUEUR.items()))
        d = p if rigueur else "Montant, en euros."
        return [{"name": o, "inputSchema": {"properties": {a: {"description": d}}}}, {"name": "autre", "inputSchema": {}}]

    def test_juger(self):
        from charge import sonde_mcp as s
        self.assertTrue(s.juger(self.outils(True), "maxi")["ok"])
        self.assertFalse(s.juger(self.outils(False), "maxi")["ok"])      # le serveur sans variante de l'atelier
        self.assertTrue(s.juger(self.outils(False), "aucune")["ok"])
        self.assertFalse(s.juger(self.outils(True), "aucune")["ok"])
        self.assertFalse(s.juger([], "maxi")["ok"])                      # catalogue vide : jamais « ok »

    def test_serveur_muet(self):
        from charge import sonde_mcp as s
        self.assertEqual(s.main(["http://127.0.0.1:9/mcp", "--delai", "2"]), 2)

    def test_qualite_calme_serveur_dedie(self):
        q = open(os.path.join(DEPOT, "pod", "atelier", "qualite_calme.sh")).read()
        self.assertIn('VARIANTE_Q="${VARIANTE_QUALITE:-maxi}"', q)
        self.assertIn('--variante "$VARIANTE_Q"', q)
        self.assertIn('BANQUE_VARIANTE="$VARIANTE_Q" BANQUE_MCP_URL="$URL_MQ"', q)
        self.assertIn('charge.sonde_mcp "$URL_MQ" --attendu "$VARIANTE_Q"', q)
        self.assertNotIn('BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp"', q)   # plus jamais le serveur sans variante
        self.assertLess(q.index("charge.sonde_mcp"), q.index("-m charge.calme"))
        self.assertIn('( exec 9>&-; sleep 15; kill -KILL "$mq_pid"', q)      # arrêt borné, le garde sans le verrou
        self.assertIn("( exec 9>&-; unset X30_VERROU_TENU X30_VERROU_FD;", q)   # sans le verrou de la carte


class TestCorpusXz(unittest.TestCase):
    def test_aller_retour(self):
        with tempfile.TemporaryDirectory() as t:
            c = os.path.join(t, "c.jsonl"); open(c, "w").write('{"a": 1}\n' * 5000)
            h = sl.compresser(c, c + ".xz")
            self.assertEqual(h, sl.sha_fichier(c)); self.assertEqual(sl.sha_xz(c + ".xz"), h)
            self.assertFalse(os.path.exists(c + ".xz.tmp"))
            o = os.path.join(t, "o.jsonl")
            self.assertEqual(sl.decompresser(c + ".xz", o, attendu=h), h)
            self.assertEqual(sl.sha_fichier(o), h); self.assertFalse(os.path.exists(o + ".tmp"))

    def test_refus(self):
        with tempfile.TemporaryDirectory() as t:
            c = os.path.join(t, "c.jsonl"); open(c, "w").write("{}\n")
            sl.compresser(c, c + ".xz")
            o = os.path.join(t, "o.jsonl")
            with self.assertRaises(ValueError):
                sl.decompresser(c + ".xz", o)          # pas le corpus certifié : rien n'est laissé
            self.assertFalse(os.path.exists(o)); self.assertFalse(os.path.exists(o + ".tmp"))
            self.assertEqual(sl.main(["decompresser", c + ".xz", o]), 1)
            open(c + ".zst", "wb").write(b"x")
            with self.assertRaises(ValueError):
                sl.decompresser(c + ".zst", o)
            open(os.path.join(t, "abime.xz"), "wb").write(b"pas du xz")
            self.assertEqual(sl.main(["decompresser", os.path.join(t, "abime.xz"), o]), 1)
            self.assertFalse(os.path.exists(o))

    def test_machine_sans_zstd(self):
        """sft-lfm2.sh lit le .xz par Python ; le .zst seulement derrière « command -v zstd »."""
        m = open(os.path.join(DEPOT, "pod", "atelier", "sft-lfm2.sh")).read()
        self.assertIn('charge.sft_lfm2 decompresser "$CORPUS.xz" "$CORPUS"', m)
        self.assertIn("command -v zstd", m)
        mac = open(os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh")).read()
        self.assertIn("corpus-lfm2/corpus.jsonl.xz", mac)
        self.assertNotRegex(re.sub(r"#.*", "", mac), r"\bzstd\b")

    def test_image_sans_ces_binaires(self):
        d = open(os.path.join(DEPOT, "docker", "Dockerfile")).read()
        apt = re.search(r"apt-get install -y --no-install-recommends \\\n(.*?)\\\n", d).group(1).split()
        for b in ("zstd", "xz-utils", "jq", "bc", "wget", "pigz", "pv", "parallel", "gawk"):
            self.assertNotIn(b, apt)

    def test_scripts_de_la_machine(self):
        """Aucun binaire absent de l'image appelé en position de commande, sauf juste après un « command -v » du même."""
        pos = r"(?:^|[|;&({]|\$\(|\b(?:then|do|else|exec|nohup|env|timeout(?:\s+-\S+)*\s+\S+))\s*"
        fautes = []
        for f in scripts_machine():
            L = open(f, errors="replace").read().splitlines()
            for i, l in enumerate(L):
                code = re.sub(r"(^|\s)#.*", "", l)
                for b in HORS_IMAGE:
                    if re.search(pos + re.escape(b) + r"(?=\s|$|;|\))", code):
                        garde = any(re.search(r"command -v " + re.escape(b) + r"\b", L[j]) for j in range(max(0, i - 3), i + 1))
                        if not garde:
                            fautes.append(f"{os.path.relpath(f, DEPOT)}:{i + 1}: {b}")
        self.assertEqual(fautes, [])
        for f in (os.path.join(DEPOT, "pod", "sft_lfm2.py"), os.path.join(DEPOT, "charge", "sft_lfm2.py")):
            s = open(f).read()
            for b in HORS_IMAGE:
                self.assertNotRegex(s, r"[\"']" + re.escape(b) + r"[\"']", f)

    def test_le_controle_attrape_l_incident(self):
        """Le contrôle ci-dessus aurait attrapé la ligne fautive du 22/11."""
        pos = r"(?:^|[|;&({]|\$\(|\b(?:then|do|else|exec|nohup|env|timeout(?:\s+-\S+)*\s+\S+))\s*"
        l = 'if [ ! -s "$CORPUS" ] && [ -s "$CORPUS.zst" ]; then zstd -d -q -f "$CORPUS.zst" -o "$CORPUS" || ko "x"; fi'
        self.assertRegex(l, pos + "zstd" + r"(?=\s|$|;|\))")
        self.assertNotRegex('ko "corpus : décompression xz en échec"', pos + "xz" + r"(?=\s|$|;|\))")

    def test_chaleur(self):
        def juger(lignes):
            with tempfile.NamedTemporaryFile("w", delete=False) as f:
                f.write("\n".join(lignes) + "\n")
            r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-chaleur.sh"), "--juger", f.name], capture_output=True, text=True, timeout=60)
            os.remove(f.name)
            return r.returncode, r.stdout
        sain = [f"MESURE {60 + i // 3}, 70, 1980, 699.5, 0x0000000000000004" for i in range(19)]
        self.assertEqual(juger(sain)[0], 0)
        chaud = [f"MESURE {60 + i * 2}, 90, 465, 450.0, 0x0000000000000020" for i in range(19)]   # le 19/11 : 87 °C, SW Thermal
        self.assertEqual(juger(chaud)[0], 1)
        self.assertEqual(juger(["MESURE 60, 70, 1980, 699, 0x4"] * 3)[0], 2)

    def test_constantes(self):
        self.assertEqual(sl.CORPUS_SHA256, "f4ba6191a136000bfe0352766960bcb64eb56a2aec06765f8cc392ec086ac109")
        porte = os.path.expanduser("~/.cache/agent-sous-charge/corpus-lfm2/21-11/construction.json")
        if os.path.exists(porte):
            self.assertEqual(json.load(open(porte))["corpus_sha256"], sl.CORPUS_SHA256)
            self.assertEqual(json.load(open(porte))["sequences"], sl.CORPUS_SEQUENCES)


class TestLocation2(unittest.TestCase):
    """(location 2 du 22/11, pod/page-depense-sft-lfm2-v2.md) corpus v2, époques, qualité par époque et de LFM2 brut,
    ouverture sans le 26B ; chaque défaut est celui de la location 1."""

    def test_corpus_v2_epingle(self):
        self.assertEqual(sl.corpus_sha("v1"), sl.CORPUS_SHA256)
        self.assertEqual(sl.corpus_sha("v2"), "723d017a89f1aae0d9732cd8fa353e7becfe4687244554d9beadc8fe20e4d092")
        self.assertEqual(sl.corpus_sha("v3"), "6da9163b5beb1b2d24b612bafb9cb20fa7e22affb6453c393caa7587f4499d68")
        with self.assertRaises(ValueError):
            sl.corpus_sha("v4")
        c = os.path.expanduser("~/.cache/agent-sous-charge/corpus-lfm2/v2-22-11/construction.json")
        if os.path.exists(c):
            j = json.load(open(c))
            self.assertEqual((j["corpus_sha256"], j["sequences"], j["conversations"]),
                             (sl.CORPUS_V2_SHA256, sl.CORPUS_V2_SEQUENCES, sl.CORPUS_V2_CONVERSATIONS))
            ok, r = sl.porte_corpus("v2", os.path.dirname(c))
            self.assertTrue(ok, r)
            self.assertFalse(sl.porte_corpus("v1", os.path.dirname(c))[0])   # la porte du v2 ne vaut pas pour le v1

    def porte(self, d, n=137, ok=True, sha=None, contenu=b"x\n"):
        open(os.path.join(d, "corpus.jsonl"), "wb").write(contenu)
        json.dump({"ok": ok, "controles": [{"controle": f"c{i}", "ok": ok} for i in range(n)]}, open(os.path.join(d, "porte.json"), "w"))
        json.dump({"corpus_sha256": sha or sl.sha_fichier(os.path.join(d, "corpus.jsonl"))}, open(os.path.join(d, "construction.json"), "w"))

    def test_porte_corpus(self):
        with tempfile.TemporaryDirectory() as d:
            self.porte(d)
            h = sl.sha_fichier(os.path.join(d, "corpus.jsonl"))
            old = sl.CORPUS["v2"]["sha256"]
            try:
                sl.CORPUS["v2"]["sha256"] = h
                self.assertTrue(sl.porte_corpus("v2", d)[0])
                self.porte(d, n=113); self.assertIn("137 attendus", sl.porte_corpus("v2", d)[1])
                self.porte(d, ok=False); self.assertFalse(sl.porte_corpus("v2", d)[0])
                self.porte(d, sha="0" * 64); self.assertIn("construction.json", sl.porte_corpus("v2", d)[1])
                self.porte(d, contenu=b"autre\n", sha=h); self.assertIn("corpus.jsonl", sl.porte_corpus("v2", d)[1])
            finally:
                sl.CORPUS["v2"]["sha256"] = old
            self.assertFalse(sl.porte_corpus("v9", d)[0])

    def test_epoques(self):
        e = sl.epoques_qualite
        self.assertEqual(e(1, ""), [1]); self.assertEqual(e(1, None), [1]); self.assertEqual(e(3, ""), [3])   # défaut : la dernière
        self.assertEqual(e(3, "2 3"), [2, 3]); self.assertEqual(e(3, "3,2"), [2, 3])
        for n, l in ((3, "2"), (3, "2 2 3"), (3, "0 3"), (3, "4"), (6, "6"), (0, ""), (3, "deux")):
            with self.assertRaises(ValueError):
                e(n, l)
        self.assertEqual(sl.main(["epoques", "3", "2"]), 2)
        self.assertEqual(sl.main(["corpus", "v4"]), 2)

    def test_aucun_candidat_de_plus(self):
        """(location 2) les époques intermédiaires se refusionnent dans le dossier de lfm2-8b-a1b-sft : charge/x30.py inchangé."""
        self.assertEqual(sorted(n for n in x30.CANDIDATS if n.startswith("lfm2-8b-a1b-sft")), ["lfm2-8b-a1b-sft"])
        m = open(os.path.join(DEPOT, "pod", "atelier", "sft-lfm2.sh")).read()
        self.assertIn('sed -e "s/^NOM=.*/NOM=$nq_/" "$CQ" > "$cf_"', m)   # seul le nom de la qualité change
        self.assertIn("servir_epoque \"$e_\"", m)
        self.assertIn('if [ "$pc" = 0 ] && ! servir_epoque "$EPOQUES"; then', m)   # la dernière remise avant la phase 5
        self.assertEqual(sl.EPOQUES_MAX, 5)

    def test_adaptateur_par_epoque(self):
        """Le choix de l'adaptateur à fusionner pour chaque époque, y compris les plans réduits par la règle de durée."""
        f = sl.adaptateur_pour_epoque

        def ad(d, pas, faites=None):
            os.makedirs(d, exist_ok=True)
            json.dump({"pas": pas, "epoques_faites": faites}, open(os.path.join(d, "adaptateur.json"), "w"))
            open(os.path.join(d, "adaptateur.safetensors"), "w").write("x")
        with tempfile.TemporaryDirectory() as E:
            ad(E, 300, 1.0)
            self.assertEqual(f(E, 1, 1, False), (E, ""))          # la location 1 : l'adaptateur final, sans rien dire
            self.assertEqual(f(E, 3, 3, False), (E, ""))
        with tempfile.TemporaryDirectory() as E:                  # le plan entier : chaque époque son dossier
            ad(E, 915, 3.0)
            for e in (1, 2, 3):
                ad(os.path.join(E, f"epoque-{e}"), 305 * e)
            self.assertEqual(f(E, 2, 3, True), (os.path.join(E, "epoque-2"), ""))
            self.assertEqual(f(E, 3, 3, True), (os.path.join(E, "epoque-3"), ""))
        with tempfile.TemporaryDirectory() as E:                  # réduit à 2,4 époques : la 3e prend le final, dit
            ad(E, 732, 2.4)
            for e in (1, 2):
                ad(os.path.join(E, f"epoque-{e}"), 305 * e)
            self.assertEqual(f(E, 2, 3, True), (os.path.join(E, "epoque-2"), ""))
            ch, note = f(E, 3, 3, True)
            self.assertEqual(ch, E); self.assertIn("incomplète", note); self.assertIn("2.4", note)
        with tempfile.TemporaryDirectory() as E:                  # réduit pile à la fin de l'époque 2 : mesurée une fois
            ad(E, 610, 2.0)
            for e in (1, 2):
                ad(os.path.join(E, f"epoque-{e}"), 305 * e)
            ch, note = f(E, 2, 3, True)
            self.assertIsNone(ch); self.assertIn("une seule fois", note)
            self.assertEqual(f(E, 3, 3, True)[0], E)
        with tempfile.TemporaryDirectory() as E:                  # réduit sous 2 époques : la 2e non atteinte
            ad(E, 500, 1.64)
            ad(os.path.join(E, "epoque-1"), 305)
            ch, note = f(E, 2, 3, True)
            self.assertIsNone(ch); self.assertIn("non atteinte", note)
            self.assertEqual(f(E, 3, 3, True)[0], E)
            r = subprocess.run([os.sys.executable, "-m", "charge.sft_lfm2", "adaptateur_epoque", E, "2", "3", "1"], capture_output=True,
                               text=True, cwd=DEPOT, timeout=60)
            self.assertEqual(r.returncode, 0); self.assertEqual(r.stdout.split("\n")[0], ""); self.assertIn("non atteinte", r.stdout)

    def test_cli_sha_par_version(self):
        with tempfile.TemporaryDirectory() as t:
            c = os.path.join(t, "c.jsonl"); open(c, "w").write("{}\n")
            self.assertEqual(sl.main(["sha", c]), 1)
            self.assertEqual(sl.main(["sha", c, "--corpus", "v2"]), 1)
            self.assertEqual(sl.main(["sha", c, "--corpus", "v3"]), 1)
            self.assertEqual(sl.main(["sha", c, "--corpus", "v4"]), 2)
            sl.compresser(c, c + ".xz")
            self.assertEqual(sl.main(["decompresser", c + ".xz", os.path.join(t, "o"), "--corpus", "v2"]), 1)
            self.assertFalse(os.path.exists(os.path.join(t, "o")))

    def test_configuration_de_qualite_brut(self):
        b = x30.lire_config(os.path.join(DEPOT, "pod", "atelier", "configs", "qualite-lfm2-brut.env"))
        s = x30.lire_config(CQ)
        self.assertEqual((b["NOM"], b["MODELE"]), ("q-lfm2-brut", "lfm2-8b-a1b"))
        self.assertEqual({k: v for k, v in b.items() if k not in ("NOM", "MODELE")}, {k: v for k, v in s.items() if k not in ("NOM", "MODELE")})
        self.assertEqual(x30.args_instance(b), x30.args_instance(s))
        self.assertTrue(x30.place_memoire(b)["tient"])

    def test_scripts_defauts_inchanges(self):
        m = open(os.path.join(DEPOT, "pod", "atelier", "sft-lfm2.sh")).read()
        for t in ('CORPUS_V="${SFT_CORPUS:-v1}"', 'EPOQUES="${SFT_EPOQUES:-1}"', 'QUALITE_BRUT="${SFT_QUALITE_BRUT:-0}"',
                  'SFT_QUALITE_RESERVE_MIN="${SFT_QUALITE_RESERVE_MIN:-50}"', 'SFT_APRES_MIN="${SFT_APRES_MIN:-$(( 5 + NQ_ * (10 + SFT_QUALITE_RESERVE_MIN) ))}"',
                  '[ "$CORPUS_V" != v1 ] && EN_PLUS_E+=(--sha "$CORPUS_SHA")', '[ "$EPOQUES" != 1 ] && EN_PLUS_E+=(--epoques "$EPOQUES")',
                  '[ "$PAR_EPOQUE" = 1 ] && EN_PLUS_E+=(--sauver-par-epoque)', 'adaptateur_epoque "$ENTR" "$e_" "$EPOQUES" "$PAR_EPOQUE"',
                  '[ "${l_:-0}" -ge 24 ] || ko "disque : ${l_:-?} Gio libres, 24 exigés (fusion 16 Gio et l\'adaptateur)"'):
            self.assertIn(t, m)
        self.assertEqual(5 + 1 * (10 + 50), 65)   # une seule qualité : les 65 min de la location 1
        i = open(os.path.join(DEPOT, "pod", "atelier", "installer.sh")).read()
        self.assertIn('SANS_26B="${SFT_SANS_26B:-0}"', i)
        self.assertIn('if [ "$SANS_26B" != 1 ] && { ! fait fusion || [ ! -f "$FUSION/fusion.json" ]; }; then', i)
        self.assertIn('--exclude "*.safetensors"', i)
        x = open(os.path.join(DEPOT, "pod", "x30-26b.sh")).read()
        self.assertIn('MODELES=gemma26\n', x)
        self.assertIn('[ "${SFT_SANS_26B:-0}" = 1 ] && MODELES=""', x)
        self.assertLess(x.index('source "$ICI/reglages-seance.sh"'), x.index('[ "${SFT_SANS_26B:-0}" = 1 ] && MODELES=""'))
        self.assertIn("SFT_SANS_26B", x[x.index("REGLAGES_NOMS="):x.index("\n", x.index("REGLAGES_NOMS="))])
        mc = open(os.path.join(DEPOT, "pod", "marches-commun.sh")).read()
        self.assertIn('[ -z "${MODELES// /}" ] || fait "poids-${MODELES%% *}"', mc)
        mac = open(os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh")).read()
        for t in ('SFT_CORPUS="${SFT_CORPUS:-v1}"', 'SFT_EPOQUES="${SFT_EPOQUES:-1}"', 'SFT_QUALITE_BRUT="${SFT_QUALITE_BRUT:-0}"',
                  'SFT_SANS_26B="${SFT_SANS_26B:-0}"', "SFT_QUALITE_EPOQUES=${SFT_QUALITE_EPOQUES// /,}"):
            self.assertIn(t, mac)

    def test_lanceur_refuse_les_reglages_faux(self):
        with tempfile.TemporaryDirectory() as t:
            for env, msg in (({"SFT_CORPUS": "v4"}, "SFT_CORPUS vaut v1, v2 ou v3"), ({"SFT_EPOQUES": "3", "SFT_QUALITE_EPOQUES": "2"}, "la dernière (3)"),
                             ({"SFT_SANS_26B": "oui"}, "SFT_SANS_26B vaut 0 ou 1"), ({"SFT_QUALITE_BRUT": "2"}, "SFT_QUALITE_BRUT vaut 0 ou 1"),
                             ({"SFT_EPOQUES": "x"}, "SFT_EPOQUES"), ({"SFT_DUREE_MIN": "1h"}, "SFT_DUREE_MIN")):
                r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh"), "--a-sec", t], capture_output=True, text=True,
                                   env=dict(os.environ, **env), timeout=60)
                self.assertEqual(r.returncode, 3, env)
                self.assertIn(msg, r.stderr, env)
            # le v2 demandé sur le corpus du v1 : refusé à l'empreinte (le dossier du v1 n'est jamais pris pour le v2)
            c = os.path.join(t, "corpus.jsonl"); open(c, "w").write("{}\n")
            r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh"), "--a-sec", t], capture_output=True, text=True,
                               env=dict(os.environ, CORPUS_LFM2=c, SFT_CORPUS="v2"), timeout=60)
            self.assertEqual(r.returncode, 3)
            self.assertIn(sl.CORPUS_V2_SHA256, r.stderr)

    def test_faux_hf_tokenizer(self):
        with tempfile.TemporaryDirectory() as t:
            src = os.path.join(t, "tok"); os.makedirs(src)
            open(os.path.join(src, "tokenizer.json"), "w").write("{}")
            open(os.path.join(src, "x.safetensors"), "w").write("poids")
            hf = os.path.join(DEPOT, "pod", "a-sec-h100", "hf")
            rev = "4d7ae4984b7db7de8f8457170b3f1a419ee76d52"
            env = dict(os.environ, HF_HOME=os.path.join(t, "hf"), FAUX_HF_GEMMA_TOKENIZER=src)
            subprocess.run(["bash", hf, "download", "google/gemma-4-26B-A4B-it", "--revision", rev, "--exclude", "*.safetensors"], env=env, check=True)
            d = os.path.join(t, "hf", "hub", "models--google--gemma-4-26B-A4B-it", "snapshots", rev)
            self.assertEqual(os.listdir(d), ["tokenizer.json"])
            env.pop("FAUX_HF_GEMMA_TOKENIZER")
            subprocess.run(["bash", hf, "download", "google/gemma-4-26B-A4B-it", "--revision", "r2", "--exclude", "*.safetensors"], env=env, check=True)
            self.assertFalse(os.path.exists(os.path.join(t, "hf", "hub", "models--google--gemma-4-26B-A4B-it", "snapshots", "r2")))


class TestLocation3(unittest.TestCase):
    """(location 3 du 22/11, pod/page-depense-sft-lfm2-v3.md) corpus v3, 5 époques, qualités 5, 4, 3, phase 5 hors chemin."""

    def test_corpus_v3_epingle(self):
        self.assertEqual(sl.corpus_sha("v3"), sl.CORPUS_V3_SHA256)
        self.assertEqual((sl.CORPUS["v3"]["conversations"], sl.CORPUS["v3"]["sequences"], sl.CORPUS["v3"]["controles"]), (2451, 4827, 24))
        self.assertEqual(sl.main(["corpus", "v3", "controles"]), 0)
        c = os.path.expanduser("~/.cache/agent-sous-charge/corpus-lfm2/v3-22-11/construction.json")
        if os.path.exists(c):
            ok, r = sl.porte_corpus("v3", os.path.dirname(c))
            self.assertTrue(ok, r)
            self.assertFalse(sl.porte_corpus("v2", os.path.dirname(c))[0])    # la porte du v3 ne vaut pas pour le v2
            self.assertFalse(sl.porte_corpus("v1", os.path.dirname(c))[0])

    def test_porte_v3_exige_ses_24_controles(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "corpus.jsonl"), "wb").write(b"x\n")
            h = sl.sha_fichier(os.path.join(d, "corpus.jsonl"))
            json.dump({"corpus_sha256": h}, open(os.path.join(d, "construction.json"), "w"))
            old = sl.CORPUS["v3"]["sha256"]
            try:
                sl.CORPUS["v3"]["sha256"] = h
                for n, attendu in ((24, True), (137, False), (23, False)):
                    json.dump({"ok": True, "controles": [{"controle": f"c{i}", "ok": True} for i in range(n)]}, open(os.path.join(d, "porte.json"), "w"))
                    self.assertEqual(sl.porte_corpus("v3", d)[0], attendu, n)
            finally:
                sl.CORPUS["v3"]["sha256"] = old

    def test_cinq_epoques_et_qualites_5_4_3(self):
        e = sl.epoques_qualite
        self.assertEqual(e(5, "3 4 5"), [3, 4, 5]); self.assertEqual(e(5, "5,4,3"), [3, 4, 5]); self.assertEqual(e(5, ""), [5])
        for n, l in ((5, "3 4"), (6, "6"), (5, "3 3 5"), (5, "6 5")):
            with self.assertRaises(ValueError):
                e(n, l)
        self.assertEqual(sl.main(["epoques", "5", "3 4 5"]), 0)
        self.assertEqual(sl.main(["epoques", "6", "6"]), 2)
        # le plan de 5 époques : 5 adaptateurs par époque, le dernier = le final (adaptateur_pour_epoque)
        with tempfile.TemporaryDirectory() as t:
            def ad(d, pas, faites=None):
                os.makedirs(d, exist_ok=True)
                json.dump({"pas": pas, "epoques_faites": faites}, open(os.path.join(d, "adaptateur.json"), "w"))
                open(os.path.join(d, "adaptateur.safetensors"), "w").write("x")
            for k in range(1, 6):
                ad(os.path.join(t, f"epoque-{k}"), 305 * k, k)
            ad(t, 1525, 5)
            for k in (3, 4):
                ch, note = sl.adaptateur_pour_epoque(t, k, 5, True)
                self.assertEqual(ch, os.path.join(t, f"epoque-{k}"), note)
            ch, _ = sl.adaptateur_pour_epoque(t, 5, 5, True)
            self.assertTrue(ch.endswith("epoque-5") or ch == t, ch)

    def test_atelier_phase_5_hors_chemin_par_reglage(self):
        m = open(os.path.join(DEPOT, "pod", "atelier", "sft-lfm2.sh")).read()
        self.assertIn('SANS_VITESSE="${SFT_SANS_VITESSE:-0}"', m)
        self.assertIn('case "$SANS_VITESSE" in 0|1) ;; *) journal "sft-lfm2 : REFUS', m)
        # validé AVANT l'entraînement (pas après 2 h de SFT) et jamais sur le chemin de la phase 5
        self.assertLess(m.index('SANS_VITESSE="${SFT_SANS_VITESSE:-0}"'), m.index("2. SFT LoRA BF16"))
        self.assertIn('[ "$SANS_VITESSE" = 1 ] && [ "$pc" = 0 ] && { journal "sft-lfm2 : phase 5 hors chemin (SFT_SANS_VITESSE=1)"; pc=7; }', m)
        self.assertLess(m.index("pc=7; }"), m.index('if [ "$pc" = 0 ] && ! servir_epoque "$EPOQUES"; then'))   # pas de remise de la dernière époque
        self.assertLess(m.index("pc=7; }"), m.index('if [ "$pc" = 0 ]; then\n  journal "sft-lfm2 : 4. vitesse'))
        x = open(os.path.join(DEPOT, "pod", "x30-26b.sh")).read()
        self.assertIn("SFT_SANS_VITESSE", x[x.index("REGLAGES_NOMS="):x.index("\n", x.index("REGLAGES_NOMS="))])
        self.assertIn("SFT_SANS_VITESSE SFT_CORPUS", x[x.index("ATTENTE_GRILLE_S"):])
        mac = open(os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh")).read()
        self.assertIn('SFT_SANS_VITESSE="${SFT_SANS_VITESSE:-0}"', mac)
        self.assertIn("SFT_SANS_VITESSE=$SFT_SANS_VITESSE", mac)

    def test_defaut_inchange_sans_reglage(self):
        """Sans SFT_SANS_VITESSE, la phase 5 est jouée comme à la location 2 (la valeur 0 est celle par défaut)."""
        mac = open(os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh")).read()
        self.assertIn('SFT_SANS_VITESSE="${SFT_SANS_VITESSE:-0}"', mac)

    def test_lanceur_refuse_les_reglages_faux_du_v3(self):
        with tempfile.TemporaryDirectory() as t:
            for env, msg in (({"SFT_SANS_VITESSE": "2"}, "SFT_SANS_VITESSE vaut 0 ou 1"), ({"SFT_EPOQUES": "5", "SFT_QUALITE_EPOQUES": "3 4"}, "la dernière (5)"),
                             ({"SFT_EPOQUES": "x"}, "SFT_EPOQUES")):
                r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh"), "--a-sec", t], capture_output=True, text=True,
                                   env=dict(os.environ, **env), timeout=60)
                self.assertEqual(r.returncode, 3, env)
                self.assertIn(msg, r.stderr, env)
            # le v3 demandé sur un autre corpus : refusé à l'empreinte du v3
            c = os.path.join(t, "corpus.jsonl"); open(c, "w").write("{}\n")
            r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "sft-lfm2-mac.sh"), "--a-sec", t], capture_output=True, text=True,
                               env=dict(os.environ, CORPUS_LFM2=c, SFT_CORPUS="v3"), timeout=60)
            self.assertEqual(r.returncode, 3)
            self.assertIn(sl.CORPUS_V3_SHA256, r.stderr)


if __name__ == "__main__":
    unittest.main()

class TestCorpusV4dNonEpingle(unittest.TestCase):
    def test_refus_et_v3_inchange(self):
        from charge import sft_lfm2 as s
        with self.assertRaisesRegex(ValueError, "corpus v4d non épinglé"):
            s.corpus_sha("v4d")
        self.assertFalse(s.porte_corpus("v4d", "/inexistant")[0])
        self.assertEqual(s.corpus_sha("v3"), s.CORPUS_V3_SHA256)
        self.assertEqual(s.main(["corpus", "v4d"]), 2)
