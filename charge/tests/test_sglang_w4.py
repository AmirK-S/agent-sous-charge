"""L'atelier SGLang et 4 bits (préparé le 19/11/2026, rien de loué ; pod/page-depense-sglang-w4.md) : la clé MOTEUR, les
arguments et la place d'une instance SGLang, le vidage de son cache, ses métriques, les prérequis de l'installation, la
marge qui déclenche la recherche du plafond, et la grille pod/atelier/grilles/atelier-sglang-w4.yaml (ordre et coût).

  python -m unittest charge.tests.test_sglang_w4 -v
"""
import hashlib
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, DEPOT)
from charge import sondes, x30  # noqa: E402

GRILLE = os.path.join(DEPOT, "pod", "atelier", "grilles", "atelier-sglang-w4.yaml")


def cfg(**k):
    return x30.valider({"NOM": "essai", **k})


def sg(**k):
    return cfg(**{"MOTEUR": "sglang", "N_INSTANCES": 1, "MPS": 0, "POIDS": "fp8", "MTP_K": 3, "HOTE_GIO_TOTAL": 0, **k})


def balayeur():
    sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
    import balayer
    return balayer


class TestCleMoteur(unittest.TestCase):
    def test_empreintes_de_vllm_inchangees(self):
        # la clé MOTEUR (défaut vllm) n'entre pas dans l'empreinte : celles d'avant le 19/11 restent les mêmes
        c = cfg(N_INSTANCES=2, MPS=1, MTP_K=3, ENV_EN_PLUS="VLLM_USE_V2_MODEL_RUNNER=0")
        # (porte 0, 20/11) la clé MODELE au défaut (gemma26) n'y entre pas non plus
        ancienne = hashlib.sha256(json.dumps({k: c[k] for k in x30.CLES if k not in ("NOM", "MOTEUR", "MODELE", "SUFFIX_K")}, sort_keys=True).encode()).hexdigest()[:12]
        self.assertEqual(x30.empreinte(c), ancienne)
        self.assertNotEqual(x30.empreinte(c), x30.empreinte({**c, "MOTEUR": "sglang", "HOTE_GIO_TOTAL": 0, "ENV_EN_PLUS": ""}))

    def test_moteur_inconnu_et_refus_de_sglang(self):
        with self.assertRaises(x30.ErreurConfig):
            cfg(MOTEUR="trt")
        for k in ({"POIDS": "w4a16"}, {"API_SERVEURS": 2}, {"ASYNC": "oui"}, {"GRAPHES_MAX": 1024}, {"NSYS": 1},
                  {"ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0"}, {"ARGS_EN_PLUS": "--mem-fraction-static 0.9"},
                  {"ARGS_EN_PLUS": "--speculative-num-steps 5"}, {"ARGS_EN_PLUS": "--tp-size 2"}, {"ARGS_EN_PLUS": "--port=9"}):
            with self.assertRaises(x30.ErreurConfig, msg=str(k)):
                sg(**k)
        with self.assertRaises(x30.ErreurConfig):   # l'hôte doit être explicite (le défaut de vLLM, 400, refusé)
            cfg(MOTEUR="sglang", N_INSTANCES=1)
        self.assertEqual(sg(ARGS_EN_PLUS="--schedule-policy lpm")["MOTEUR"], "sglang")

    def test_lire_et_ecrire_la_cle(self):
        d = tempfile.mkdtemp(); f = os.path.join(d, "c.env")
        x30.ecrire_config(sg(NOM="sg1"), f)
        self.assertEqual(x30.lire_config(f)["MOTEUR"], "sglang")
        open(f, "w").write("NOM=v\nN_INSTANCES=2\n")
        self.assertEqual(x30.lire_config(f)["MOTEUR"], "vllm")


class TestArgumentsEtPlace(unittest.TestCase):
    def test_arguments_sglang(self):
        a = x30.args_instance(sg(MNS=64, MBT=4096))
        s = " ".join(a)
        for x in ("--max-running-requests 64", "--chunked-prefill-size 4096", "--context-length 32768", "--quantization fp8",
                  "--speculative-algorithm NEXTN", f"--speculative-draft-model-path {x30.MTP_DEPOT}",
                  f"--speculative-draft-model-revision {x30.MTP_REVISION}", "--speculative-num-steps 3",
                  "--speculative-eagle-topk 1", "--speculative-num-draft-tokens 4", "--enable-metrics", "--enable-cache-report",
                  "--stream-interval 4"):
            self.assertIn(x, s)
        for x in ("--mem-fraction-static", "--port", "--host", "--model-path", "--hicache-size", "--gpu-memory-utilization",
                  "--speculative-config", "--max-num-seqs"):
            self.assertNotIn(x, s)
        self.assertNotIn("--speculative-algorithm", " ".join(x30.args_instance(sg(MTP_K=0))))
        h = " ".join(x30.args_instance(cfg(MOTEUR="sglang", N_INSTANCES=1, HOTE_GIO_TOTAL=200)))
        self.assertIn("--enable-hierarchical-cache --hicache-size 200", h)
        # toutes les options passées existent dans la liste vérifiée sur la machine (verifier_sglang.py)
        for o in (x for x in a if x.startswith("--")):
            self.assertTrue(o in x30.SGLANG_OPTIONS or o in ("--tool-call-parser",), o)

    def test_place_une_instance_tient_deux_refusees(self):
        p1 = x30.place_memoire(sg())
        self.assertTrue(p1["tient"], p1["raisons"])
        self.assertEqual(p1["u_instance"], 0.94)
        self.assertAlmostEqual(p1["part_statique_gio"], round(0.94 * x30.CARTE_GIO - x30.SGLANG_MARGE_GIO, 2))
        self.assertGreater(p1["cache_gio"], 30)
        p2 = x30.place_memoire(sg(N_INSTANCES=2, MPS=1))
        self.assertFalse(p2["tient"])
        self.assertTrue(any("BF16 transitoires" in r for r in p2["raisons"]), p2["raisons"])
        # la place de vLLM ne change pas (clés d'avant)
        self.assertEqual(set(x30.place_memoire(cfg())) - {"moteur"}, set(x30.place_memoire(cfg())))

    def test_fraction_statique(self):
        # la première instance sur une carte vide ; la seconde, à part égale, sur ce qui reste
        self.assertEqual(x30.fraction_sglang(66.46, 79.0), 0.841)
        self.assertEqual(x30.fraction_sglang(29.2, 41.0), 0.712)
        for s, l in ((70, 60), (2, 79), (30, 0)):
            with self.assertRaises(x30.ErreurConfig):
                x30.fraction_sglang(s, l)

    def test_place_reelle_d_un_journal_sglang(self):
        d = tempfile.mkdtemp(); f = os.path.join(d, "vllm.log")
        r = subprocess.run([sys.executable, os.path.join(DEPOT, "pod", "a-sec-h100", "faux_sglang_memoire.py"), "0.841", "fp8",
                            os.path.join(d, "carte"), "3"], capture_output=True, text=True)
        open(f, "w").write(r.stdout)
        p = x30.place_reelle(f)
        self.assertEqual((p["moteur"], p["poids_gio"], p["fraction_statique"], p["frozen_kv_mtp"]), ("sglang", 26.34, 0.841, True))
        self.assertGreater(p["cache_tokens"], 0); self.assertGreater(p["cache_gio"], 30)
        # le FP8 en ligne sur une carte déjà à moitié prise : l'OOM, et c'est une erreur fatale
        open(os.path.join(d, "carte"), "w").write(f"{os.getpid()} 40\n")
        r = subprocess.run([sys.executable, os.path.join(DEPOT, "pod", "a-sec-h100", "faux_sglang_memoire.py"), "0.7", "fp8",
                            os.path.join(d, "carte"), "3"], capture_output=True, text=True)
        self.assertIn("OOM", r.stdout)
        open(f, "w").write(r.stdout)
        self.assertTrue(x30.erreur_fatale(x30.extrait_plantage(f)))


class FauxSglang(http.server.BaseHTTPRequestHandler):
    occupe = 2   # les premiers vidages refusés : des requêtes en cours (comme scheduler.py, flush_cache)
    appels = 0

    def do_POST(self):
        if self.path.startswith("/flush_cache"):
            FauxSglang.appels += 1
            if FauxSglang.appels <= FauxSglang.occupe:
                self.send_response(400); self.end_headers(); self.wfile.write(b"Cache not flushed.")
            else:
                self.send_response(200); self.end_headers(); self.wfile.write(b"Cache flushed.\n")
        else:
            self.send_response(404); self.end_headers()

    def log_message(self, *a):
        pass


class TestVidageEtMetriques(unittest.TestCase):
    def test_vidage_sglang_reessaye_jusqu_au_repos(self):
        s = http.server.HTTPServer(("127.0.0.1", 0), FauxSglang)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        u = f"http://127.0.0.1:{s.server_port}"
        try:
            FauxSglang.appels, FauxSglang.occupe = 0, 2
            r = x30.vider_cache([u], drainage_max_s=20, moteur="sglang")
            self.assertTrue(r["ok"]); self.assertEqual(r["instances"][u]["tentatives"], 3)
            self.assertEqual(r["instances"][u]["route"], "/flush_cache")
            FauxSglang.appels, FauxSglang.occupe = 0, 10 ** 6
            r = x30.vider_cache([u], drainage_max_s=1.5, moteur="sglang")
            self.assertFalse(r["ok"]); self.assertIn("pas de vidage", r["instances"][u]["raison"])
            # la route de vLLM sur un serveur SGLang : absente (404), dite, jamais un faux succès
            r = x30.vider_cache([u], drainage_max_s=1, essais=1, moteur="vllm")
            self.assertFalse(r["ok"])
        finally:
            s.shutdown()

    def test_metriques_de_sglang(self):
        t = ('sglang:num_running_reqs{model_name="m",tp_rank="0"} 7\nsglang:num_queue_reqs{model_name="m"} 2\n'
             'sglang:token_usage{model_name="m"} 0.31\nsglang:spec_accept_length{model_name="m"} 3.2\n'
             'sglang:spec_accept_length{model_name="m2"} 3.0\nsglang:spec_accept_rate{model_name="m"} 0.73\n'
             'sglang:generation_tokens_total{model_name="m"} 1000\n')
        v = sondes.extraire_vllm(sondes.lire_prometheus(t))
        self.assertEqual((v["running"], v["waiting"], v["kv"], v["tokens_generes"]), (7, 2, 0.31, 1000))
        self.assertEqual(x30.spec_sglang(t), {"spec_accept_length": 3.1, "spec_accept_rate": 0.73})
        self.assertEqual(x30.spec_sglang(""), {"spec_accept_length": None, "spec_accept_rate": None})


class TestPrerequisEtMarge(unittest.TestCase):
    def test_prerequis(self):
        et = tempfile.mkdtemp()
        self.assertEqual(x30.prerequis(sg(), et)[0], "attendre")
        self.assertEqual(x30.prerequis(cfg(POIDS="w4a16"), et)[0], "attendre")
        self.assertEqual(x30.prerequis(cfg(), et), ("pret", ""))
        open(os.path.join(et, "sglang.incompatible"), "w").write("pip en échec\n")
        self.assertEqual(x30.prerequis(sg(), et), ("refuse", "SGLang indisponible : pip en échec"))
        os.remove(os.path.join(et, "sglang.incompatible")); open(os.path.join(et, "venv-sglang.fait"), "w").write("x")
        self.assertEqual(x30.prerequis(sg(), et)[0], "pret")
        open(os.path.join(et, "quantification.fait"), "w").write("x")
        self.assertEqual(x30.prerequis(cfg(POIDS="w4a16"), et)[0], "pret")

    def test_marge(self):
        e = lambda **k: {"type": "essai", "config": "a", "mode": "moteur", "etat": x30.TENU, "debit": 535, "tour_p95_s": 4.8,   # noqa: E731
                         "premier_token_p99_s": 0.5, "id": "a-01-535", **k}
        self.assertEqual(x30.marge_suffisante([e()], "a"), (True, ""))
        self.assertFalse(x30.marge_suffisante([e(tour_p95_s=7.5)], "a")[0])
        self.assertFalse(x30.marge_suffisante([e(premier_token_p99_s=1.5)], "a")[0])
        self.assertFalse(x30.marge_suffisante([e(etat=x30.SATURE)], "a")[0])
        self.assertFalse(x30.marge_suffisante([e(id="a-01-535-temoin-ouverture", temoin="ouverture")], "a")[0])
        self.assertFalse(x30.marge_suffisante([], "a")[0])
        # la référence du 19/11 juste sous son plafond (615 : 6,02 s ; 1,23 s) n'a PAS de marge
        self.assertFalse(x30.marge_suffisante([e(debit=615, tour_p95_s=6.02, premier_token_p99_s=1.23)], "a")[0])


class TestGrille(unittest.TestCase):
    def test_grille_valide_ordre_et_conditions(self):
        b = balayeur()
        g = b.charger_grille(GRILLE)
        noms = [c["NOM"] for c in g["configs"]]
        self.assertEqual(noms, ["sw-reference", "sw-sg-fp8x1", "sw-sg-fp8x2-mps", "sw-w4x2-mps", "sw-w4x3-mps",
                                "sw-sg-fp8x1-plafond", "sw-w4x2-mps-plafond", "sw-w4x3-mps-plafond"])
        self.assertEqual(g["temoin"]["config"], "sw-reference"); self.assertEqual(g["temoin"]["debit"], 535)
        # deux paires A/A de la référence à 615/min juste après le témoin d'ouverture (l'effet d'ordre du 19/11)
        self.assertEqual(g["aa_ouverture"], {"config": "sw-reference", "debit": 615, "paires": 2})
        c = {x["NOM"]: x for x in g["configs"]}
        self.assertTrue(all(c[n]["depart"] == 535 and c[n]["max_essais"] == 1 for n in noms if not n.endswith("plafond")))
        self.assertEqual({n: c[n]["si_marge"] for n in noms if n.endswith("plafond")},
                         {"sw-sg-fp8x1-plafond": "sw-sg-fp8x1", "sw-w4x2-mps-plafond": "sw-w4x2-mps", "sw-w4x3-mps-plafond": "sw-w4x3-mps"})
        self.assertEqual({n for n in noms if c[n]["MOTEUR"] == "sglang"}, {"sw-sg-fp8x1", "sw-sg-fp8x2-mps", "sw-sg-fp8x1-plafond"})
        self.assertEqual({n for n in noms if c[n]["POIDS"] == "w4a16"}, {"sw-w4x2-mps", "sw-w4x3-mps", "sw-w4x2-mps-plafond", "sw-w4x3-mps-plafond"})
        # la place : SGLang une instance tient, deux refusées avant tout démarrage ; le 4 bits à trois tient (estimé)
        self.assertTrue(x30.place_memoire({k: v for k, v in c["sw-sg-fp8x1"].items() if k in x30.CLES})["tient"])
        self.assertFalse(x30.place_memoire({k: v for k, v in c["sw-sg-fp8x2-mps"].items() if k in x30.CLES})["tient"])
        self.assertTrue(x30.place_memoire({k: v for k, v in c["sw-w4x3-mps"].items() if k in x30.CLES}, consomme_gio=17.0)["tient"])
        # le plafond a la même empreinte que son criblage (mêmes réglages), un autre nom (une recherche à part)
        e = lambda n: x30.empreinte({k: v for k, v in c[n].items() if k in x30.CLES})   # noqa: E731
        self.assertEqual(e("sw-sg-fp8x1"), e("sw-sg-fp8x1-plafond")); self.assertEqual(e("sw-w4x3-mps"), e("sw-w4x3-mps-plafond"))

    def test_si_marge_attend_sa_reference_puis_decide(self):
        b = balayeur()
        d = tempfile.mkdtemp()
        ancien = (b.AT, b.RES)
        b.AT, b.RES = d, os.path.join(d, "resultats.jsonl")
        try:
            c = {"NOM": "p", "si_marge": "a"}
            ok, r = b.condition(c)
            self.assertIsNone(ok, r)                         # « a » pas encore jouée : on attend, rien n'est marqué
            b.marquer_config("a", "fini")
            ok, r = b.condition(c)
            self.assertFalse(ok); self.assertIn("aucun essai", r)
            b.ecrire({"type": "essai", "config": "a", "mode": "moteur", "etat": x30.TENU, "debit": 535, "tour_p95_s": 5.0,
                      "premier_token_p99_s": 0.6, "id": "a-01-535"})
            self.assertEqual(b.condition(c), (True, ""))
        finally:
            b.AT, b.RES = ancien

    def test_grille_refuse_si_marge_mal_place(self):
        b = balayeur()
        d = tempfile.mkdtemp(); f = os.path.join(d, "g.json")
        json.dump({"nom": "g", "configs": [{"NOM": "p", "si_marge": "a"}, {"NOM": "a"}]}, open(f, "w"))
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(f)

    def test_aa_ouverture_validee_et_jouee_une_fois(self):
        b = balayeur()
        d = tempfile.mkdtemp(); f = os.path.join(d, "g.json")
        for a in ({"config": "x", "debit": 615}, {"config": "a", "debit": 10}, {"config": "a", "debit": 615, "paires": 9},
                  {"config": "a", "debit": 615, "autre": 1}):
            json.dump({"nom": "g", "aa_ouverture": a, "configs": [{"NOM": "a"}]}, open(f, "w"))
            with self.assertRaises(x30.ErreurConfig, msg=str(a)):
                b.charger_grille(f)
        json.dump({"nom": "g", "aa_ouverture": {"config": "a", "debit": 615}, "configs": [{"NOM": "a"}]}, open(f, "w"))
        self.assertEqual(b.charger_grille(f)["aa_ouverture"]["config"], "a")
        # jouée une fois : les paires de la première grille qui en nomme, puis plus jamais (reprise)
        anciens = (b.AT, b.RES, b.GRILLES, b.paires_aa)
        appels = []
        b.AT, b.RES, b.GRILLES = d, os.path.join(d, "resultats.jsonl"), os.path.join(d, "grilles")
        os.makedirs(b.GRILLES); json.dump({"nom": "g", "aa_ouverture": {"config": "a", "debit": 615}, "configs": [{"NOM": "a"}]},
                                          open(os.path.join(b.GRILLES, "001-g.json"), "w"))
        b.paires_aa = lambda gnom, cfgs, debit, n, base: appels.append((gnom, [c["NOM"] for c in cfgs], debit, n)) or {
            "t": 1, "configs": [c["NOM"] for c in cfgs], "debit": debit, "effet_ordre": {"verdict": "absent", "paires": ["egaux", "egaux"]}, "interrompu": None,
            "paires": [{"passages": [{}, {}], "trafic": {"identique": True}}] * 2}
        try:
            b.aa_ouverture(); b.aa_ouverture()
            self.assertEqual(appels, [("001-g.json", ["a"], 615, 2)])
            self.assertEqual([l["type"] for l in b.resultats()], ["aa_ouverture"])
        finally:
            b.AT, b.RES, b.GRILLES, b.paires_aa = anciens

    def test_cout_sous_le_plafond(self):
        """Le tableau de coût de la grille (commentaires) : chaque étape a sa durée et son coût au tarif dit ; le total
        attendu et le total au pire tiennent sous la location permise par le plafond mécanique de 15 $."""
        t = open(GRILLE, encoding="utf-8").read()
        lignes = [l for l in t.splitlines() if re.match(r"^#.*\d+ min\s+(\[[0-9,]+\] )?[0-9,]+ \$$", l)]
        self.assertEqual(len(lignes), 16)   # les étapes 0 à 13, la reprise des A/A et les replis
        att = pire = 0.0
        minutes_att = minutes_pire = 0
        for l in lignes:
            m = re.search(r"(?:\[(\d+)\] )?(\d+) min\s+(?:\[([0-9,]+)\] )?([0-9,]+) \$$", l)
            self.assertIsNotNone(m, l)
            mp, ma, cp, ca = m.groups()
            ma, ca = int(ma), float(ca.replace(",", "."))
            mp, cp = int(mp or ma), float((cp or str(ca)).replace(",", "."))
            self.assertAlmostEqual(ca, ma * 1.75 / 60, delta=0.02, msg=l)    # le coût est bien la durée au tarif
            self.assertAlmostEqual(cp, mp * 1.75 / 60, delta=0.02, msg=l)
            att += ca; pire += cp; minutes_att += ma; minutes_pire += mp
        reserve = 0.4 + 1.6 + 1.5          # trafic, disque arrêté 48 h, robots (réservés par louer_vast.py --seance x30)
        permis = 15.0 - reserve            # la location que l'échéance absolue laisse
        self.assertLess(att, permis)       # l'attendu tient sous le plafond mécanique, réserve comprise
        self.assertEqual((minutes_att, minutes_pire), (381, 577))
        self.assertIn("Location attendue ≈ 6 h 21 ≈ 11,1 $", t); self.assertIn("au pire ≈ 9 h 37 ≈ 16,8 $", t)
        self.assertAlmostEqual(att, 11.1, delta=0.06); self.assertAlmostEqual(pire, 16.8, delta=0.06)
        # au pire, la location dépasserait ce que l'échéance permet : la grille dit ce qui n'est alors pas joué
        self.assertGreater(pire, permis)
        self.assertIn("les plafonds du 4 bits\n#  ne sont pas joués", t)
        self.assertIn("rien ne dépasse 15 $", t)


class TestRelectureSol(unittest.TestCase):
    """La relecture de Sol de l'atelier SGLang et 4 bits (19/11) : repli sans MTP de SGLang, longueur rendue par appel,
    comparaisons indécises après des paires A/A suspectes, commandes complètes."""

    def test_repli_sans_mtp_de_sglang(self):
        b = balayeur()
        d = tempfile.mkdtemp()
        ancien = (b.AT, b.RES, b.GRILLES, b.servir)
        b.AT, b.RES, b.GRILLES = d, os.path.join(d, "resultats.jsonl"), os.path.join(d, "grilles")
        os.makedirs(os.path.join(d, "configs"))
        try:
            for code, attendu in ((8, True), (10, True), (6, False)):
                b.servir = lambda c, code=code: (code, "échec simulé")
                cfg = {**sg(NOM=f"sg-{code}"), "depart": 535, "max_essais": 1}
                self.assertIs(b.servir_pour(cfg), False)
                f = os.path.join(d, "configs", f"auto-sg-{code}-sans-mtp.json")
                self.assertEqual(os.path.exists(f), attendu, code)
                if attendu:
                    c = json.load(open(f))["configs"][0]
                    self.assertEqual((c["MOTEUR"], c["MTP_K"], c["N_INSTANCES"]), ("sglang", 0, 1))
                    self.assertNotIn("--speculative-algorithm", x30.args_instance({k: v for k, v in c.items() if k in x30.CLES}))
        finally:
            b.AT, b.RES, b.GRILLES, b.servir = ancien

    def test_longueur_rendue_par_appel(self):
        a = lambda g, n=10, s="ok", **k: {"type": "appel", "statut": s, "generes": g, "longueur_demandee": n, "conv": "c", "tour": 0,   # noqa: E731
                                          "rang": 0, "usage_explicite": True, "fin_raison": "length", "fin_done": True, **k}
        # (seconde relecture de Sol) une usage absente (generes = morceaux), une fin sans finish_reason ou sans [DONE] : écart
        for k in ({"usage_explicite": False}, {"fin_raison": None}, {"fin_done": False}):
            self.assertFalse(x30.longueurs_rejeu([a(10, **k)] * 10)["ok"], k)
        self.assertTrue(x30.longueurs_rejeu([a(10)] * 1000)["ok"])
        self.assertTrue(x30.longueurs_rejeu([a(10)] * 999 + [a(9)])["ok"])            # 0,1 % : sous le seuil (0,2 %)
        r = x30.longueurs_rejeu([a(10)] * 990 + [a(4)] * 10)                          # 1 % : l'essai n'est pas mesuré
        self.assertFalse(r["ok"]); self.assertEqual(r["ecarts"], 10)
        self.assertTrue(x30.longueurs_rejeu([a(10)] * 10 + [a(0, s="erreur")])["ok"])  # un appel en erreur est une panne ailleurs
        self.assertIsNone(x30.longueurs_rejeu([{"type": "appel", "statut": "ok", "generes": 3}])["ok"])

    def test_aa_suspect_rend_les_comparaisons_indecises(self):
        d = tempfile.mkdtemp()
        e = {"type": "essai", "id": "a-01-535", "config": "a", "identite": "i", "mode": "moteur", "debit": 535, "etat": x30.TENU,
             "poids": "fp8", "n": 2, "mps": 1, "mtp": 3, "t": 1}
        for verdict, indecis in (("absent", False), ("suspect", True), ("inexploitable", True), ("mixte", False)):
            with open(os.path.join(d, "resultats.jsonl"), "w") as f:
                f.write(json.dumps(e) + "\n")
                f.write(json.dumps({"type": "aa", "configs": ["a"], "debit": 615, "effet_ordre": {"verdict": verdict, "paires": []}}) + "\n")
            r = x30.resume(d, 1.75)
            self.assertEqual(bool(r["comparaisons_indecises"]), indecis, verdict)
            self.assertEqual(all(l.get("comparaison") == "indécise" for l in r["lignes"]), indecis)
            self.assertEqual("COMPARAISONS INDÉCISES" in x30.texte_resume(r), indecis)

    def test_flux_sans_usage_ni_fin_en_ecart(self):
        # (seconde relecture de Sol) flux sans usage, sans [DONE], sans finish_reason, deux morceaux pour deux demandés
        import asyncio
        import httpx
        from charge.modele import MesureAppel, Suivi, appeler

        def gerer(requete):
            corps = 'data: {"choices": [{"text": "a"}]}\n\ndata: {"choices": [{"text": "b"}]}\n\n'
            return httpx.Response(200, content=corps.encode(), headers={"content-type": "text/event-stream"})

        async def un():
            async with httpx.AsyncClient(transport=httpx.MockTransport(gerer)) as h:
                m = MesureAppel("c", 0, 0, 0.0)
                await appeler(h, "http://x/v1/completions", {"prompt": [1], "max_tokens": 2}, m, lambda: 0.0, Suivi())
                return m
        m = asyncio.run(un())
        self.assertEqual((m.generes, m.usage_explicite, m.fin_done, m.fin_raison), (2, False, False, None))
        r = x30.longueurs_rejeu([{**m.ligne(), "type": "appel", "longueur_demandee": 2}])
        self.assertFalse(r["ok"]); self.assertEqual(r["ecarts"], 1)

    def test_recuperation_automatique_bornee(self):
        lv = __import__("importlib").import_module("louer_vast") if os.path.join(DEPOT, "pod") in sys.path else None
        if lv is None:
            sys.path.insert(0, os.path.join(DEPOT, "pod"))
            import louer_vast as lv
        d = tempfile.mkdtemp(); f = os.path.join(d, "s-machine.json"); al = os.path.join(d, "s-ALERTE.txt")
        json.dump({"id": 7, "stockage_go_mois": 0.15, "disque_go": 180}, open(f, "w"))
        # réussie au second essai : la récupération (copie vérifiée, preuve, destruction vérifiée) rend l'instance absente
        etat = ["arretee"]; appels = []
        def lancer():   # la seconde récupération copie, vérifie et fait détruire
            appels.append(1)
            if len(appels) == 2:
                etat[0] = "absente"
            return 1
        self.assertEqual(lv.recuperer_auto(f, 7, al, lambda: etat[0], lancer=lancer, essais=2, delai_s=0), 0)
        self.assertEqual(len(appels), 2); self.assertFalse(os.path.exists(al))
        # toujours arrêtée après les essais bornés : elle reste arrêtée, une ALERTE avec le coût du disque par jour
        appels.clear()
        self.assertEqual(lv.recuperer_auto(f, 7, al, lambda: "arretee", lancer=lambda: appels.append(1) or 1, essais=2, delai_s=0), 1)
        self.assertEqual(len(appels), 2); self.assertIn("0.9 $ par jour", open(al).read())
        # refus du budget de la récupération (code 3) : pas de second essai
        appels.clear()
        lv.recuperer_auto(f, 7, al, lambda: "arretee", lancer=lambda: appels.append(1) or 3, essais=3, delai_s=0)
        self.assertEqual(len(appels), 1)
        # l'arrêt conservé voulu (FIN_ARRET_CONSERVE) : jamais récupéré
        open(os.path.join(d, "s.conservee"), "w").write("1")
        appels.clear()
        self.assertEqual(lv.recuperer_auto(f, 7, al, lambda: "arretee", lancer=lambda: appels.append(1) or 0, essais=2, delai_s=0), 0)
        self.assertEqual(appels, [])

    def test_recuperation_tuee_ou_redemarree_arrete_le_gpu(self):
        """(troisième relecture de Sol, P0) une récupération qui rend la main avec l'instance redémarrée (expirée, tuée) :
        la garde l'arrête et le vérifie ; une instance qui tourne au départ est arrêtée avant la récupération ; une
        seule récupération par défaut (la réserve n'est comptée qu'une fois)."""
        sys.path.insert(0, os.path.join(DEPOT, "pod"))
        import louer_vast as lv
        d = tempfile.mkdtemp(); f = os.path.join(d, "s-machine.json"); al = os.path.join(d, "s-ALERTE.txt")
        json.dump({"id": 7, "stockage_go_mois": 0.15, "disque_go": 180}, open(f, "w"))
        etat = ["arretee"]; arrets = []
        def lancer():
            etat[0] = "marche"   # le script a redémarré l'instance puis a été tué (code 124) sans son piège
            return 124
        def arreter():
            arrets.append(1); etat[0] = "arretee"
        os.environ["GARDE_ATTENTE_S"] = "0"
        try:
            r = lv.recuperer_auto(f, 7, al, lambda: etat[0], lancer=lancer, delai_s=0, arreter=arreter)
        finally:
            os.environ.pop("GARDE_ATTENTE_S", None)
        self.assertEqual(r, 1); self.assertEqual(etat[0], "arretee"); self.assertEqual(len(arrets), 1)
        self.assertIn("ARRÊTÉE SANS PREUVE après 1", open(al).read())
        # une instance qui tourne au départ : arrêtée et vérifiée, puis récupérée (la récupération la détruit)
        etat[0] = "marche"; arrets.clear(); lances = []
        def lancer_ok():
            lances.append(1); etat[0] = "absente"; return 0
        os.environ["GARDE_ATTENTE_S"] = "0"
        try:
            r = lv.recuperer_auto(f, 7, al, lambda: etat[0], lancer=lancer_ok, delai_s=0, arreter=arreter)
        finally:
            os.environ.pop("GARDE_ATTENTE_S", None)
        self.assertEqual(r, 0); self.assertEqual(len(arrets), 1); self.assertEqual(len(lances), 1)

    def test_memoire_du_conteneur_pas_de_l_hote(self):
        """(séance du 20/11) sur un hôte partagé, l'état de départ compare la mémoire du cgroup, pas celle de l'hôte entier."""
        import charge.x30 as x
        d = tempfile.mkdtemp()
        mi = os.path.join(d, "meminfo")
        open(mi, "w").write("MemTotal: 2113230360 kB\nMemAvailable: 2010281140 kB\nShmem: 29856848 kB\n")
        cg = os.path.join(d, "cg"); os.makedirs(cg)
        open(os.path.join(cg, "memory.stat"), "w").write("anon 10737418240\nfile 900000000000\nshmem 1073741824\n")
        open(os.path.join(cg, "memory.max"), "w").write("max\n")
        os.environ["X30_CGROUP"] = cg
        try:
            m = x.memoire_hote(mi)
        finally:
            os.environ.pop("X30_CGROUP", None)
        self.assertEqual(m["source"], "cgroup")
        self.assertEqual(m["utilise_kio"], (10737418240 + 1073741824) // 1024)   # anon + shmem, sans le cache de fichiers
        self.assertEqual(m["hote_utilise_kio"], 2113230360 - 2010281140)
        self.assertIsNone(m["cgroup_limite_kio"])
        # cgroup v1
        cg1 = os.path.join(d, "cg1", "memory"); os.makedirs(cg1)
        open(os.path.join(cg1, "memory.stat"), "w").write("cache 5\ntotal_rss 2048\ntotal_shmem 1024\n")
        open(os.path.join(cg1, "memory.limit_in_bytes"), "w").write("734439407616\n")
        os.environ["X30_CGROUP"] = os.path.join(d, "cg1")
        try:
            m = x.memoire_hote(mi)
        finally:
            os.environ.pop("X30_CGROUP", None)
        self.assertEqual((m["source"], m["utilise_kio"], m["cgroup_limite_kio"]), ("cgroup", 3, 734439407616 // 1024))
        # sans cgroup lisible : l'hôte, dit
        os.environ["X30_CGROUP"] = os.path.join(d, "absent")
        try:
            self.assertEqual(x.memoire_hote(mi)["source"], "hote")
        finally:
            os.environ.pop("X30_CGROUP", None)

    def test_aa_ouverture_complete_sinon_reprise_puis_indecis(self):
        b = balayeur()
        d = tempfile.mkdtemp()
        anciens = (b.AT, b.RES, b.GRILLES, b.paires_aa)
        b.AT, b.RES, b.GRILLES = d, os.path.join(d, "resultats.jsonl"), os.path.join(d, "grilles")
        os.makedirs(b.GRILLES)
        json.dump({"nom": "g", "aa_ouverture": {"config": "a", "debit": 615, "paires": 2}, "configs": [{"NOM": "a"}]},
                  open(os.path.join(b.GRILLES, "001-g.json"), "w"))
        p_ok = {"passages": [{}, {}], "trafic": {"identique": True}}
        bonne = {"paires": [p_ok, p_ok], "effet_ordre": {"verdict": "absent", "paires": ["egaux", "egaux"]}, "interrompu": None}
        # (Sol) la première paire « absent », la seconde interrompue : incomplète
        coupee = {"paires": [p_ok], "effet_ordre": {"verdict": "absent", "paires": ["egaux"]}, "interrompu": "temps ou arrêt"}
        try:
            self.assertTrue(b.aa_complete(bonne, 2)); self.assertFalse(b.aa_complete(coupee, 2))
            self.assertFalse(b.aa_complete({**bonne, "effet_ordre": {"verdict": "absent", "paires": ["egaux", "inexploitable"]}}, 2))
            for suite, complet, indecis in (([coupee, bonne], True, False), ([coupee, coupee], False, True)):
                open(b.RES, "w").close()
                it = iter(suite)

                def faux(gnom, cfgs, debit, n, base, it=it):
                    l = {**next(it), "type": "aa", "configs": [c["NOM"] for c in cfgs], "debit": debit, "t": len(b.resultats()) + 1}
                    b.ecrire(l)
                    return l
                b.paires_aa = faux
                b.aa_ouverture()
                o = [l for l in b.resultats() if l.get("type") == "aa_ouverture"]
                self.assertEqual((len(o), o[0]["complet"], o[0]["tentatives"]), (1, complet, 2))
                self.assertEqual(bool(x30.comparaisons_indecises(b.resultats())), indecis, suite)
        finally:
            b.AT, b.RES, b.GRILLES, b.paires_aa = anciens

    def test_commandes_completes(self):
        cs = x30.commandes_sglang_a_verifier()
        self.assertEqual(len(cs), 3)
        self.assertTrue(all("--tool-call-parser" in c and c[c.index("--tool-call-parser") + 1] == "gemma4" for c in cs))
        self.assertEqual(["--speculative-algorithm" in c for c in cs], [True, False, True])
        self.assertIn("write_through", cs[2]); self.assertIn("--hicache-write-policy", x30.SGLANG_OPTIONS)


class TestFauxSglang(unittest.TestCase):
    def test_verification_du_venv_a_sec(self):
        vtau = os.path.expanduser(os.environ.get("VTAU", "~/.cache/agent-sous-charge/venv-tau"))
        r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "a-sec-h100", "sglang-python"),
                            os.path.join(DEPOT, "pod", "atelier", "verifier_sglang.py"), "--version", x30.SGLANG_VERSION],
                           capture_output=True, text=True, env={**os.environ, "FAUX_DEPOT": DEPOT, "A_SEC": "1",
                                                                "VTAU": vtau if os.path.exists(vtau) else os.path.dirname(os.path.dirname(sys.executable))})
        self.assertEqual(r.returncode, 0, r.stderr)
        j = json.loads(r.stdout)
        self.assertEqual((j["sglang"], j["options_manquantes"], j["raisons"]), (x30.SGLANG_VERSION, [], []))
        r = subprocess.run(["bash", os.path.join(DEPOT, "pod", "a-sec-h100", "sglang-python"),
                            os.path.join(DEPOT, "pod", "atelier", "verifier_sglang.py"), "--version", "9.9.9"],
                           capture_output=True, text=True, env={**os.environ, "FAUX_DEPOT": DEPOT, "A_SEC": "1",
                                                                "VTAU": vtau if os.path.exists(vtau) else os.path.dirname(os.path.dirname(sys.executable))})
        self.assertEqual(r.returncode, 1); self.assertIn("version", r.stderr)


if __name__ == "__main__":
    unittest.main()
