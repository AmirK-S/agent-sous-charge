"""Les règles de l'atelier ×30 (charge/x30.py), la grille initiale, le balayage et la location (--seance x30) à sec.

  python -m unittest charge.tests.test_x30 -v
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, DEPOT)
from charge import x30  # noqa: E402


def cfg(**k):
    return x30.valider({"NOM": "essai", **k})


class TestBudget(unittest.TestCase):
    def test_echeance_20_dollars_arret_dur_19(self):
        e = x30.echeance(1000, 2.0, 1.8)
        self.assertEqual(e["fin_absolue"], 1000 + int((20 - 1.8) / 2.0 * 3600))
        self.assertEqual(e["fin_seance"], min(e["fin_absolue"] - 1020, 1000 + int(19 / 2.0 * 3600)))
        self.assertEqual(e["arret_dur_usd"], 19.0)
        # réserve faible : c'est l'arrêt dur à 19 $ qui borne la fin de l'atelier
        e = x30.echeance(0, 2.0, 0.1)
        self.assertEqual(e["fin_seance"], int(19 / 2.0 * 3600))

    def test_echeance_refuse_plus_de_20_ou_un_arret_dur_trop_haut(self):
        with self.assertRaises(ValueError):
            x30.echeance(0, 2.0, 0.5, plafond=21)
        with self.assertRaises(ValueError):
            x30.echeance(0, 2.0, 0.5, arret_dur=19.5)
        with self.assertRaises(ValueError):
            x30.echeance(0, 0, 0.5)

    def test_depense(self):
        e = x30.echeance(0, 2.0, 1.0)
        d = x30.depense(e, 3600)
        self.assertEqual(d["location_usd"], 2.0)
        self.assertEqual(d["tout_compris_usd"], 3.0)


class TestConfig(unittest.TestCase):
    def test_defauts_la_finale_v9(self):
        c = cfg()
        self.assertEqual((c["N_INSTANCES"], c["POIDS"], c["MTP_K"], c["MNS"], c["MBT"], c["U_INSTANCE"]), (2, "fp8", 3, 64, 4096, 0.47))
        a = x30.args_instance(c)
        for x in ("--max-num-batched-tokens", "4096", "--max-num-seqs", "64", "--gpu-memory-utilization", "0.47", "--kv-offloading-size",
                  "200", "--prefix-cache-retention-interval", "32", "--stream-interval", "4", "--enable-logging-iteration-details", "--cudagraph-metrics"):
            self.assertIn(x, a)
        self.assertIn('"num_speculative_tokens":3', a[a.index("--speculative-config") + 1])
        self.assertNotIn("--quantization", a)     # le FP8 vient du script de service, le 4 bits de config.json
        self.assertNotIn("--api-server-count", a)

    def test_trois_instances_place_et_hote(self):
        c = cfg(N_INSTANCES=3, POIDS="w4a16", MPS=1)
        self.assertEqual(c["U_INSTANCE"], 0.313)
        a = x30.args_instance(c)
        self.assertEqual(a[a.index("--kv-offloading-size") + 1], "133")

    def test_leviers(self):
        a = x30.args_instance(cfg(MTP_K=0, API_SERVEURS=2, GRAPHES_MAX=1024, ASYNC="oui"))
        self.assertNotIn("--speculative-config", a)
        self.assertEqual(a[a.index("--api-server-count") + 1], "2")
        self.assertEqual(a[a.index("--max-cudagraph-capture-size") + 1], "1024")
        self.assertIn("--async-scheduling", a)
        self.assertIn("--no-async-scheduling", x30.args_instance(cfg(ASYNC="non")))

    def test_refus(self):
        for k in ({"N_INSTANCES": 4}, {"POIDS": "int8"}, {"MTP_K": 9}, {"U_INSTANCE": 0.5, "N_INSTANCES": 2}, {"RETENTION": 40},
                  {"GRAPHES_MAX": 256}, {"ASYNC": "peut-etre"}, {"ARGS_EN_PLUS": "--quantization fp8"}, {"NOM": "Avec Espace"},
                  {"NSYS": 1, "PYSPY_PARENT": 1}, {"PYSPY_PARENT": 2}):
            with self.assertRaises(x30.ErreurConfig, msg=str(k)):
                cfg(**k)

    def test_fichier_cle_inconnue_refusee(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "c.env")
        open(f, "w").write("NOM=a\nN_INSTANCE=3\n")
        with self.assertRaises(x30.ErreurConfig):
            x30.lire_config(f)
        open(f, "w").write("# commentaire\nNOM=a\nN_INSTANCES=3\nPOIDS=w4a16\nMPS=1\nARGS_EN_PLUS='--enforce-eager'\n")
        c = x30.lire_config(f)
        self.assertEqual((c["N_INSTANCES"], c["ARGS_EN_PLUS"]), (3, "--enforce-eager"))
        x30.ecrire_config(c, f + "2")
        self.assertEqual(x30.lire_config(f + "2"), c)
        self.assertEqual(x30.empreinte(c), x30.empreinte({**c, "NOM": "autre"}))
        self.assertNotEqual(x30.empreinte(c), x30.empreinte({**c, "MTP_K": 4}))


class TestPlace(unittest.TestCase):
    def test_fp8_deux_instances_tient_trois_jamais(self):
        p = x30.place_memoire(cfg())
        self.assertTrue(p["tient"])
        self.assertAlmostEqual(p["cache_gio"], 0.47 * 79.22 - 26.34 - 0.96 - 0.37, places=1)   # ≈ 9,6 Gio (9,41 mesurés)
        p = x30.place_memoire(cfg(N_INSTANCES=3))
        self.assertFalse(p["tient"])
        self.assertLess(p["cache_gio"], 0)

    def test_w4a16_trois_instances(self):
        # 22,84 G paramètres d'experts en int4 par groupes de 32 (4,5 bits) + le reste : ≈ 16 Gio de point de contrôle
        consomme = x30.consomme_w4a16(int(16.0 * 2**30), int(0.8 * 2**30))
        p = x30.place_memoire(cfg(N_INSTANCES=3, POIDS="w4a16"), consomme)
        self.assertTrue(p["tient"], p)
        self.assertGreater(p["cache_gio"], 4)
        with self.assertRaises(x30.ErreurConfig):
            x30.place_memoire(cfg(POIDS="w4a16"))

    def test_place_reelle(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "vllm.log")
        open(f, "w").write("INFO Model loading took 16.40 GiB memory\nINFO Available KV cache memory: 6.12 GiB\n"
                           "INFO GPU KV cache size: 123,456 tokens\nINFO Using CompressedTensorsWNA16MoEMethod\nINFO Marlin\n")
        r = x30.place_reelle(f)
        self.assertEqual((r["poids_gio"], r["cache_gio"], r["cache_tokens"], r["methode_moe"], r["marlin"]),
                         (16.4, 6.12, 123456, "CompressedTensorsWNA16MoEMethod", True))


class TestCalibration(unittest.TestCase):
    def enreg(self, partie="dev", tache="W1-fraude-01"):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "conversations.jsonl")
        with open(f, "w") as o:
            o.write(json.dumps({"type": "entete", "partie": partie}) + "\n")
            for k in range(30):
                o.write(json.dumps({"type": "appel", "conv": f"{tache}#{k}", "appel": 0, "prompt_token_ids": list(range(6000 + k)),
                                    "token_ids": [7] * 40}) + "\n")
        return f, os.path.join(d, "calib.jsonl")

    def test_fenetres_de_fin_et_developpement(self):
        f, s = self.enreg()
        r = x30.calibration(f, s, n=10, longueur=2048, depot=DEPOT)
        self.assertEqual((r["echantillons"], r["partie"], r["taches_de_test"]), (10, "dev", 0))
        L = [json.loads(l)["input_ids"] for l in open(s)]
        self.assertTrue(all(len(x) == 2048 and x[-1] == 7 for x in L))   # la fin du prompt et la réponse, pas le préfixe commun

    def test_refus_du_test(self):
        f, s = self.enreg(partie="test")
        with self.assertRaises(ValueError):
            x30.calibration(f, s, depot=DEPOT)
        test = sorted(x30.taches_test(DEPOT))
        self.assertTrue(test)
        f, s = self.enreg(tache=test[0])
        with self.assertRaises(ValueError):
            x30.calibration(f, s, depot=DEPOT)


class TestEssai(unittest.TestCase):
    def test_verdicts(self):
        ok = {"ok": True, "raisons": [], "retard_injection_s": {"p99": 0.01}}
        self.assertEqual(x30.verdict_essai({"tour_p95_s": 6.0, "premier_token_p99_s": 1.0, "rates": []}, ok)["etat"], "valide")
        self.assertEqual(x30.verdict_essai({"tour_p95_s": 10.0, "premier_token_p99_s": 1.0, "rates": []}, ok)["etat"], "rejete")
        self.assertEqual(x30.verdict_essai({"tour_p95_s": 6.0, "premier_token_p99_s": 2.1, "rates": []}, ok)["etat"], "rejete")
        self.assertEqual(x30.verdict_essai({"tour_p95_s": 6.0, "premier_token_p99_s": 1.0, "rates": ["pannes"]}, ok)["etat"], "rejete")
        mal = {"ok": False, "raisons": ["retard d'injection p99 80 ms > 50 ms"], "retard_injection_s": {"p99": 0.08}}
        v = x30.verdict_essai({"tour_p95_s": 6.0, "premier_token_p99_s": 1.0, "rates": ["generateur"]}, mal)
        self.assertEqual(v["etat"], "instrument")
        self.assertEqual(x30.verdict_essai({"tour_p95_s": 12.0, "premier_token_p99_s": 1.0, "rates": []}, mal)["etat"], "rejete")
        # un générateur « ok » mais au-delà de 50 ms : jamais valide
        presque = {"ok": True, "raisons": [], "retard_injection_s": {"p99": 0.051}}
        self.assertEqual(x30.verdict_essai({"tour_p95_s": 6.0, "premier_token_p99_s": 1.0, "rates": []}, presque)["etat"], "instrument")


class TestRecherche(unittest.TestCase):
    def jouer(self, vrai_max, depart, **k):
        essais = []
        while True:
            d = x30.suivant(essais, depart, **k)
            if d is None:
                return essais
            essais.append((d, "valide" if d <= vrai_max else "rejete"))

    def test_montee_puis_bissection_a_3_pourcent(self):
        e = self.jouer(500, 328)
        h = x30.plus_haut_tenu(e)
        self.assertLessEqual(h["rejete_au_dessus"] / h["tenu"] - 1, 0.03 + 1e-9)
        self.assertLessEqual(h["tenu"], 500)
        self.assertGreater(h["tenu"], 500 / 1.03)
        self.assertEqual([d for d, _ in e[:3]], [328, 377, 434])
        self.assertLessEqual(len(e), x30.MAX_ESSAIS)

    def test_descente_sans_aucun_tenu(self):
        e = self.jouer(250, 328)
        self.assertEqual(e[:2], [(328, "rejete"), (285, "rejete")])
        self.assertTrue(x30.plus_haut_tenu(e)["tenu"])

    def test_instrument_rejoue_une_fois_puis_arret(self):
        self.assertEqual(x30.suivant([(328, "instrument")], 328), 328)
        self.assertIsNone(x30.suivant([(328, "instrument"), (328, "instrument")], 328))
        self.assertEqual(x30.suivant([(328, "instrument"), (328, "valide")], 328), 377)

    def test_borne_basse_et_plafond(self):
        self.assertTrue(x30.plus_haut_tenu([(328, "valide")])["borne_basse"])
        self.assertIsNone(x30.suivant([(328, "valide")], 328, plafond=350))

    def test_base_remplacee_des_qu_un_essai_valide_la_bat(self):
        b, ch = x30.mise_a_jour_base(None, {"etat": "valide", "debit": 328, "config": "t"})
        self.assertTrue(ch)
        b2, ch = x30.mise_a_jour_base(b, {"etat": "rejete", "debit": 400, "config": "m"})
        self.assertFalse(ch); self.assertEqual(b2["config"], "t")
        b2, ch = x30.mise_a_jour_base(b, {"etat": "valide", "debit": 328, "config": "m"})
        self.assertFalse(ch)                                    # égaler n'est pas battre
        b2, ch = x30.mise_a_jour_base(b, {"etat": "valide", "debit": 377, "config": "m"})
        self.assertTrue(ch); self.assertEqual((b2["config"], b2["debit"]), ("m", 377))
        self.assertEqual(x30.gain(377, 328), 0.1494)


def calme(d, reussites):
    os.makedirs(d, exist_ok=True)
    n = len(reussites)
    k = sum(reussites)
    json.dump({"reussite": {"total": f"{k}/{n}", "taux": k / n, "par_scenario": {}}, "palier_zero": {"tenu": True, "tour_p95_s": 3}},
              open(os.path.join(d, "rapport-calme.json"), "w"))
    with open(os.path.join(d, "journal.jsonl"), "w") as f:
        for i, r in enumerate(reussites):
            f.write(json.dumps({"type": "conversation", "conv": f"T{i}#2026", "scenario": "W1", "reussie": r, "resultat": "finie"}) + "\n")
            f.write(json.dumps({"type": "robot", "conv": f"T{i}#2026", "cout_usd": 0.0005}) + "\n")


class TestQualite(unittest.TestCase):
    def test_regle_relative_et_plancher_absolu(self):
        d = tempfile.mkdtemp()
        calme(os.path.join(d, "fp8"), [True] * 95 + [False] * 5)
        calme(os.path.join(d, "w4a16"), [True] * 93 + [False] * 7)
        q = x30.qualite(os.path.join(d, "w4a16"), os.path.join(d, "fp8"), attendus=100)
        self.assertEqual((q["ecart_points"], q["verdict"], q["tenue"], q["perdus"]), (-2.0, "tenue", True, 2))
        calme(os.path.join(d, "w4a16"), [True] * 91 + [False] * 9)
        q = x30.qualite(os.path.join(d, "w4a16"), os.path.join(d, "fp8"), attendus=100)
        self.assertEqual((q["verdict"], q["tenue"]), ("perdue", False))                       # −4 points, IC95 négatif
        # le plancher absolu (85 %) : à −2 points d'une référence à 86 %, le candidat à 84 % est perdu
        calme(os.path.join(d, "fp8"), [True] * 86 + [False] * 14)
        calme(os.path.join(d, "w4a16"), [True] * 84 + [False] * 16)
        self.assertEqual(x30.qualite(os.path.join(d, "w4a16"), os.path.join(d, "fp8"), attendus=100)["verdict"], "perdue")
        c = x30.cout_robots([d])
        self.assertAlmostEqual(c["total_usd"], 0.1, places=6)

    def test_le_cas_de_sol_tout_rate_des_deux_cotes_est_invalide(self):
        # (deuxième relecture de Sol) 360 passages identiques, tous échoués des deux côtés : jamais « tenue »
        d = tempfile.mkdtemp()
        calme(os.path.join(d, "fp8"), [False] * 360)
        calme(os.path.join(d, "w4a16"), [False] * 360)
        q = x30.qualite(os.path.join(d, "w4a16"), os.path.join(d, "fp8"))
        self.assertEqual((q["verdict"], q["tenue"]), ("invalide", False))
        # couverture incomplète : invalide
        calme(os.path.join(d, "fp8"), [True] * 340 + [False] * 20)
        calme(os.path.join(d, "w4a16"), [True] * 100)
        self.assertEqual(x30.qualite(os.path.join(d, "w4a16"), os.path.join(d, "fp8"))["verdict"], "invalide")

    def test_cle_par_empreinte_complete(self):
        a = x30.cle_qualite(x30.empreinte(cfg(POIDS="w4a16", MTP_K=3)), "/w/m-w4a16", "c1")
        self.assertNotEqual(a, x30.cle_qualite(x30.empreinte(cfg(POIDS="w4a16", MTP_K=4)), "/w/m-w4a16", "c1"))   # le MTP compte
        self.assertNotEqual(a, x30.cle_qualite(x30.empreinte(cfg(POIDS="w4a16", MTP_K=3)), "/w/m-w4a16", "c2"))   # le commit aussi
        self.assertEqual(a, x30.cle_qualite(x30.empreinte({**cfg(POIDS="w4a16", MTP_K=3), "NOM": "autre"}), "/w/m-w4a16", "c1"))


def palier(kv=(0.28, 0.35), file_=(1.4, 1.9), tour=(5.5, 5.7), t95=5.6, f99=0.8, non_finies=0, kv_tenu=False, file_tenu=True):
    """Un palier du rapport de charge.analyse (paliers[0]), aux chiffres voulus."""
    return {"conditions": {"tour_p95": True, "premier_token_p99": True, "pannes": True, "regime_stable": kv_tenu and file_tenu,
                           "generateur": True, "file_lot": True},
            "derive": {"kv": {"moitie_1": kv[0], "moitie_2": kv[1], "tenu": kv_tenu},
                       "attente": {"moitie_1": file_[0], "moitie_2": file_[1], "tenu": file_tenu},
                       "tour_p95_s": {"moitie_1": tour[0], "moitie_2": tour[1], "tenu": True}},
            "tours": {"p95_s": t95}, "premier_token": {"p99_observe_s": f99},
            "resultats": {"finie": 100, "non_finie": non_finies}, "pannes": {"nombre": non_finies}}


SAIN = {"ok": True, "raisons": [], "retard_injection_s": {"p99": 0.01}}


class TestClasses(unittest.TestCase):
    def test_le_378_de_cette_nuit_est_une_chauffe_insuffisante(self):
        # constat réel (diagnostic du 18/11, 378/min rejeté « régime non stable ») : cache 28 → 35 % (+25 % > 20 %), file
        # 1,4 → 1,9 (sous son plancher), tour p95 5,6 s, le tour qui ne monte pas d'une moitié à l'autre : pas une saturation
        c = x30.classer_essai(palier(), SAIN)
        self.assertEqual(c["etat"], x30.CHAUFFE, c)
        self.assertEqual(x30.suivant([(328, x30.TENU), (378, c["etat"])], 328), 378)         # rejoué une fois, plus long

    def test_saturation_tenu_interrompu(self):
        self.assertEqual(x30.classer_essai(palier(tour=(5.0, 6.2)), SAIN)["etat"], x30.SATURE)    # cache qui croît ET tour qui monte
        self.assertEqual(x30.classer_essai(palier(t95=10.4), SAIN)["etat"], x30.SATURE)
        self.assertEqual(x30.classer_essai(palier(kv_tenu=True), SAIN)["etat"], x30.TENU)
        self.assertEqual(x30.classer_essai(palier(kv_tenu=True, non_finies=12), SAIN)["etat"], x30.INTERROMPUE)
        mal = {"ok": False, "raisons": ["retard d'injection p99 80 ms"], "retard_injection_s": {"p99": 0.08}}
        self.assertEqual(x30.classer_essai(palier(kv_tenu=True), mal)["etat"], x30.INTERROMPUE)
        self.assertEqual(x30.classer_essai(palier(kv_tenu=True), SAIN, service_change=True)["etat"], x30.INTERROMPUE)
        self.assertEqual(x30.classer_essai({}, SAIN)["etat"], x30.INTERROMPUE)

    def test_ambigus_rejoues_une_fois_puis_arret_et_bornes_repetees(self):
        self.assertEqual(x30.suivant([(400, x30.INTERROMPUE)], 400), 400)
        self.assertIsNone(x30.suivant([(400, x30.INTERROMPUE), (400, x30.CHAUFFE)], 400))
        # le saturé à moins de 15 % au-dessus du tenu : rejoué une fois avant la bissection
        self.assertEqual(x30.suivant([(400, x30.TENU), (460, x30.SATURE)], 400), 460)
        self.assertEqual(x30.suivant([(400, x30.TENU), (460, x30.SATURE), (460, x30.SATURE)], 400), 429)
        # criblage : saturée au débit de la base, la configuration s'arrête
        self.assertIsNone(x30.suivant([(400, x30.SATURE)], 400, criblage=True))
        self.assertEqual(x30.suivant([(400, x30.SATURE)], 400), 348)

    def test_vidage_dimensionne(self):
        self.assertEqual(x30.vidage_dimensionne([]), 600)
        self.assertEqual(x30.vidage_dimensionne([60] * 98 + [300, 400]), 600)    # 1,5 × p99 (400)
        self.assertEqual(x30.vidage_dimensionne([10] * 100), 300)               # plancher

    def test_abab(self):
        T, S, C = x30.TENU, x30.SATURE, x30.CHAUFFE
        self.assertEqual(x30.decision_abab([("A", S), ("B", T), ("A", T), ("B", T)])["verdict"], "confirme")
        self.assertEqual(x30.decision_abab([("A", T), ("B", T), ("A", T), ("B", T)])["verdict"], "egalite")
        self.assertEqual(x30.decision_abab([("A", S), ("B", S), ("A", S), ("B", T)])["verdict"], "infirme")
        self.assertEqual(x30.decision_abab([("A", S), ("B", T), ("A", C), ("B", T)])["verdict"], "indecis")
        self.assertEqual(x30.decision_abab([("A", S), ("B", T)])["verdict"], "indecis")
        ancienne, x30.MARGE_PROMETTEUR = x30.MARGE_PROMETTEUR, 0.05   # la règle écrite (la répétition à sec la baisse)
        try:
            self.assertTrue(x30.prometteur(420, {"debit": 400})); self.assertFalse(x30.prometteur(415, {"debit": 400}))
        finally:
            x30.MARGE_PROMETTEUR = ancienne
        p, ch = x30.meilleur_provisoire(None, {"etat": x30.TENU, "debit": 400, "config": "c"})
        self.assertEqual((p["nature"], ch), ("provisoire", True))


class TestBudgetRobots(unittest.TestCase):
    def test_reserver_avant_refuser_au_plafond_et_appels_sans_reponse_au_maximum(self):
        from charge import budget_robots as br
        f = os.path.join(tempfile.mkdtemp(), "b.json")
        os.environ["ROBOTS_PLAFOND_USD"] = "0.01"
        try:
            m = br.cout_max(4000, 200)                                 # 2 000 tokens à 0,50 $ + 200 à 2,00 $ le million
            self.assertAlmostEqual(m, 0.0014, places=6)
            j1 = br.reserver(f, m); j2 = br.reserver(f, m)
            br.regler(f, j1, 0.0001)                                   # le coût relevé
            br.regler(f, j2, None)                                     # sans réponse : dépensé au maximum
            e = br.etat(f)
            self.assertAlmostEqual(e["depense_usd"], 0.0015, places=6); self.assertEqual(e["en_vol"], 0)
            js = [br.reserver(f, m) for _ in range(6)]                 # 0,0015 + 6 × 0,0014 = 0,0099 ≤ 0,01
            with self.assertRaises(br.PlafondRobots):
                br.reserver(f, m)                                      # réservé + dépensé atteindrait le plafond : refusé
            self.assertEqual(br.etat(f)["refus"], 1)
            # une réservation d'un processus mort : comptée dépensée au maximum
            d = json.load(open(f)); d["reserve"]["mort"] = {"usd": 0.001, "pid": 999999, "t": 0}; json.dump(d, open(f, "w"))
            self.assertEqual(br.assainir(f), 1)
            for j in js:
                br.regler(f, j, None)
            self.assertAlmostEqual(br.etat(f)["depense_usd"], 0.0015 + 6 * 0.0014 + 0.001, places=6)
        finally:
            os.environ.pop("ROBOTS_PLAFOND_USD", None)


class TestArretReel(unittest.TestCase):
    """(troisième relecture de Sol, P0-1) seul l'état RÉEL termine un arrêt : intended=stopped avec actual=running ⇒ on continue."""

    def test_la_garde_ne_prend_pas_une_intention_pour_un_arret(self):
        sys.path.insert(0, os.path.join(DEPOT, "pod"))
        import louer_vast as lv
        ancien = lv.etat_instance
        try:
            lv.etat_instance = lambda cle, ident: {"actual_status": "running", "intended_status": "stopped"}
            self.assertEqual(lv.statut("k", 1), "arret_demande")
            lv.etat_instance = lambda cle, ident: {"actual_status": "exited", "intended_status": "stopped"}
            self.assertEqual(lv.statut("k", 1), "arretee")
        finally:
            lv.etat_instance = ancien

    def test_la_machine_continue_tant_que_l_etat_reel_n_est_pas_arrete(self):
        w = tempfile.mkdtemp()
        etat = os.path.join(w, "etat-reel")
        open(etat, "w").write("marche\n")   # l'API a « accepté » l'arrêt, mais la carte tourne encore
        env = {**os.environ, "W": w, "FIN_ABSOLUE_EPOCH": str(int(time.time()) + 1), "SIMULATION": "0", "ID_INSTANCE": "777",
               "ATTENTE_PREUVE_S": "1", "MARGE_S": "0", "PERIODE_S": "0.2", "PERIODE_PREUVE_S": "0.2", "GRACE_S": "1",
               "ETAT_REEL_TEST": etat, "ATTENTE_ETAT_S": "0.3", "VAST_API": "http://127.0.0.1:9"}
        env.pop("CONTAINER_API_KEY", None)
        p = subprocess.Popen(["bash", os.path.join(DEPOT, "charge", "pod", "fin_machine.sh")], env=env)
        journal = os.path.join(w, "fin", "fin.log")
        for _ in range(300):
            if os.path.exists(journal) and open(journal).read().count("état réel encore « marche »") >= 2:
                break
            time.sleep(0.1)
        self.assertIsNone(p.poll())                                       # toujours là : elle continue d'arrêter
        open(etat, "w").write("arretee\n")
        p.wait(30)
        self.assertEqual(p.returncode, 0)
        self.assertIn("arrêtée (état réel : arretee)", open(journal).read())


class TestRobotIAAuRegistre(unittest.TestCase):
    def test_chaque_appel_reserve_avant_et_le_plafond_refuse(self):
        import asyncio
        import types
        import httpx
        from charge import budget_robots as br
        from charge.robots import ConfigRobotIA, ErreurRobot, RobotIA

        class Faux:
            def __init__(self, reponses):
                self.reponses, self.vus = list(reponses), 0

            async def post(self, *a, **k):
                self.vus += 1
                x = self.reponses.pop(0)
                if isinstance(x, Exception):
                    raise x
                return httpx.Response(200, json={"choices": [{"message": {"content": "bonjour"}}], "usage": {"cost": x}})

        conv = types.SimpleNamespace(client={}, tache=types.SimpleNamespace(consigne="c"), accueil="", graine=3)
        f = os.path.join(tempfile.mkdtemp(), "b.json")
        os.environ.update(ROBOTS_BUDGET_FICHIER=f, ROBOTS_PLAFOND_USD="0.002")
        try:
            cfg = ConfigRobotIA(tentatives=2)
            h = Faux([0.0001, httpx.ConnectError("muet"), httpx.ConnectError("muet")])
            asyncio.run(RobotIA(conv, h, "cle", cfg).premier_message())       # coût relevé : 0,0001
            with self.assertRaises(ErreurRobot):
                asyncio.run(RobotIA(conv, h, "cle", cfg).premier_message())   # deux essais sans réponse : au maximum
            e = br.etat(f)
            self.assertEqual((e["appels"], e["en_vol"]), (3, 0))
            self.assertGreater(e["depense_usd"], 0.0001 + 2 * 0.0004)
            # le plafond : l'appel suivant est refusé AVANT de partir (le client n'est pas appelé)
            os.environ["ROBOTS_PLAFOND_USD"] = str(e["depense_usd"] + 0.0001)
            h2 = Faux([0.0001])
            with self.assertRaises(ErreurRobot):
                asyncio.run(RobotIA(conv, h2, "cle", cfg).premier_message())
            self.assertEqual(h2.vus, 0)
        finally:
            for k in ("ROBOTS_BUDGET_FICHIER", "ROBOTS_PLAFOND_USD"):
                os.environ.pop(k, None)


def export_nsys(f, t0, a, b, noyaux):
    """Un export SQLite de nsys réduit aux trois tables lues (mêmes noms et colonnes que `nsys export --type sqlite`)."""
    import sqlite3
    if os.path.exists(f):
        os.remove(f)
    db = sqlite3.connect(f)
    db.execute("CREATE TABLE CUPTI_ACTIVITY_KIND_KERNEL (start INTEGER, end INTEGER)")
    db.execute("CREATE TABLE TARGET_INFO_SESSION_START_TIME (utcEpochNs INTEGER, utcTime TEXT, localTime TEXT)")
    db.execute("CREATE TABLE ANALYSIS_DETAILS (globalVid INTEGER, duration INTEGER, startTime INTEGER, stopTime INTEGER)")
    db.executemany("INSERT INTO CUPTI_ACTIVITY_KIND_KERNEL VALUES (?, ?)", noyaux)
    db.execute("INSERT INTO TARGET_INFO_SESSION_START_TIME VALUES (?, '', '')", (t0,))
    db.execute("INSERT INTO ANALYSIS_DETAILS VALUES (0, ?, ?, ?)", (b - a, a, b))
    db.commit(); db.close()


class TestNsys(unittest.TestCase):
    def test_le_symptome_du_diagnostic_et_sa_correction(self):
        # comme la clôture du 18/11 : chaque instance lancée sous « nsys launch » (l'instance 2 deux minutes après la 1),
        # les noyaux horodatés depuis le début de SA session, les bornes de la collecte (0 → 25 s) sur une autre base ;
        # les deux moteurs ALTERNENT (un pas sur deux chacun, 1 ms chacun)
        d = tempfile.mkdtemp()
        T0, ms = 1_800_000_000 * 10 ** 9, 10 ** 6
        n1 = [(600_000 * ms + 2 * k * ms, 600_000 * ms + (2 * k + 1) * ms) for k in range(5000)]
        n2 = [(480_000 * ms + (2 * k + 1) * ms, 480_000 * ms + (2 * k + 2) * ms) for k in range(5000)]
        a, b = os.path.join(d, "capture-1.sqlite"), os.path.join(d, "capture-2.sqlite")
        export_nsys(a, T0, 0, 25_000 * ms, n1)
        export_nsys(b, T0 + 120_000 * ms, 0, 25_000 * ms, n2)
        from charge import cloture
        vieux = cloture.nsys_sqlite([a, b])
        self.assertFalse(vieux["exploitable"])                                  # le défaut, reproduit tel quel
        self.assertEqual(vieux["part_occupee_par_moteur"], [0.0, 0.0])
        self.assertIn("ne se recouvrent pas", " ".join(vieux["raisons"]))
        r = x30.nsys_traces([a, b])
        self.assertTrue(r["exploitable_par_trace"] and r["horloge_commune"], r)
        self.assertTrue(all("étendue des noyaux" in t["base_de_la_fenetre"] for t in r["traces"]))
        self.assertAlmostEqual(r["part_recouvrement"], 0.0, places=3)           # ils alternent
        self.assertGreater(r["part_occupee"], 0.99)
        # sans horloge commune utilisable (les fenêtres UTC disjointes) : chaque trace reste exploitable seule
        export_nsys(b, T0 + 900_000 * ms, 0, 25_000 * ms, n2)
        r = x30.nsys_traces([a, b])
        self.assertTrue(r["exploitable_par_trace"]); self.assertFalse(r["horloge_commune"]); self.assertIn("impossible", r["recoupement"])


class TestVerrou(unittest.TestCase):
    """Le verrou NOYAU de la carte (deuxième relecture de Sol, P0-2) : flock sur un seul fichier, en Python et en bash."""

    def bash(self, at, script, pass_fds=(), env_en_plus=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("X30_VERROU")}
        env.update(env_en_plus or {})
        return subprocess.run(["/bin/bash", "-c", f'W={at}; SEANCE={at}/s; source {DEPOT}/pod/atelier/commun.sh; AT={at}; '
                               f'VERROU={at}/carte.verrou; VTAU={os.path.dirname(os.path.dirname(sys.executable))}; {script}'],
                              env=env, capture_output=True, text=True, pass_fds=pass_fds, timeout=60)

    def setUp(self):
        for k in ("X30_VERROU_TENU", "X30_VERROU_FD"):
            os.environ.pop(k, None)

    tearDown = setUp

    def test_un_seul_detenteur_imbrication_par_descripteur_et_mort_rendue_par_le_noyau(self):
        sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
        import verrou
        at = tempfile.mkdtemp()
        fd = verrou.prendre(at, "balayer")
        self.assertIsNotNone(fd)
        self.assertEqual(verrou.prendre(at, "banc_moteur"), fd)                  # imbriqué dans le même processus
        # un autre processus qui ouvre le fichier à neuf : refusé (bash, comme servir.sh appelé à la main)
        r = self.bash(at, "prendre_verrou servir && echo PRIS")
        self.assertNotIn("PRIS", r.stdout); self.assertIn("la carte est prise par balayer", r.stdout + r.stderr)
        # un enfant qui hérite du DESCRIPTEUR (pass_fds, comme balayer.py → servir.sh) : imbriqué, accepté
        r = self.bash(at, "prendre_verrou servir && echo PRIS", pass_fds=(fd,), env_en_plus={"X30_VERROU_TENU": "1", "X30_VERROU_FD": str(fd)})
        self.assertIn("PRIS", r.stdout, r.stderr)
        # l'annonce sans le descripteur ne suffit pas (un faux « tenu » est refusé)
        r = self.bash(at, "prendre_verrou servir && echo PRIS", env_en_plus={"X30_VERROU_TENU": "1", "X30_VERROU_FD": "77"})
        self.assertNotIn("PRIS", r.stdout)
        verrou.liberer(at, fd)
        # libre : bash le prend ; un détenteur bash qui meurt (sans rien rendre) : le noyau le rend
        r = self.bash(at, "prendre_verrou qualite && echo PRIS && kill -9 $$")
        self.assertIn("PRIS", r.stdout)
        fd2 = verrou.prendre(at, "balayer")
        self.assertIsNotNone(fd2)
        verrou.liberer(at, fd2)


class TestSortie(unittest.TestCase):
    def ess(self, config, debit, etat, ident="", identite="i1", poids="fp8"):
        return {"type": "essai", "id": ident or f"{config}-01-{debit}", "config": config, "poids": poids, "n": 2, "mps": 0, "mtp": 3,
                "debit": debit, "etat": etat, "identite": identite}

    def test_conclusion_sur_le_debit_confirme_et_la_qualite_de_la_meme_identite(self):
        ess = [self.ess("t", 328, x30.TENU), self.ess("t", 377, x30.SATURE),
               self.ess("w", 700, x30.TENU, identite="i2", poids="w4a16")]
        confirmes = [{"config": "t", "debit": 328, "nature": "référence initiale", "identite": "i1"}]
        qual = {"i1": {"tenue": True}, "i2": {"tenue": True}}
        L = x30.tableau(ess, 2.0, qual, confirmes)
        lw = next(l for l in L if l["config"] == "w")
        self.assertEqual((lw["confirme_par_min"], lw["x"], lw["provisoire_par_min"]), (None, None, 700))   # provisoire
        lt = next(l for l in L if l["config"] == "t")
        self.assertEqual((lt["confirme_par_min"], lt["x"]), (328, round(328 * 60 / 1385, 2)))
        self.assertEqual(lt["cout_carte_1000_usd"], round(2.0 / (328 * 60) * 1000, 4))
        c = x30.conclusion(L)
        self.assertFalse(c["atteignable"]); self.assertIn("PROVISOIREMENT", c["texte"])
        confirmes.append({"config": "w", "debit": 700, "nature": "confirmée par A/B/A/B", "identite": "i2"})
        self.assertTrue(x30.conclusion(x30.tableau(ess, 2.0, qual, confirmes))["atteignable"])
        self.assertFalse(x30.conclusion(x30.tableau(ess, 2.0, {"i1": {"tenue": True}}, confirmes))["atteignable"])   # sans SA qualité

    def test_le_cas_de_sol_qualite_sous_c1_confirmation_sous_c2(self):
        # (troisième relecture de Sol) qualité tenue sous l'identité c1 ; le code changé en séance, la même configuration
        # confirmée à 700/min sous c2, sans qualité pour c2 : aucune conclusion ×30
        ess = [self.ess("w", 650, x30.TENU, identite="c1", poids="w4a16"),
               self.ess("w", 700, x30.TENU, ident="w-05-700", identite="c2", poids="w4a16")]
        confirmes = [{"config": "w", "debit": 650, "nature": "référence initiale", "identite": "c1"},
                     {"config": "w", "debit": 700, "nature": "confirmée par A/B/A/B", "identite": "c2"}]
        L = x30.tableau(ess, 2.0, {"c1": {"tenue": True}}, confirmes)
        self.assertEqual(sorted((l["identite"], l["confirme_par_min"]) for l in L), [("c1", 650), ("c2", 700)])
        c = x30.conclusion(L)
        self.assertFalse(c["atteignable"]); self.assertIn("sans qualité tenue de la même identité", c["texte"])

    def test_le_cas_de_sol_base_650_passages_a_700(self):
        # (deuxième relecture de Sol) base confirmée à 650/min ; ses passages A à 700 (A/B/A/B) saturé puis tenu : aucune
        # conclusion à 700 (les passages A/B/A/B ne comptent pas dans la recherche, seule la base confirmée fait foi)
        ess = [self.ess("b", 650, x30.TENU), self.ess("b", 750, x30.SATURE),
               self.ess("b", 700, x30.SATURE, ident="b-03-700-ab1A"), self.ess("b", 700, x30.TENU, ident="b-04-700-ab3A")]
        confirmes = [{"config": "b", "debit": 650, "nature": "référence initiale", "identite": "i1"}]
        L = x30.tableau(ess, 2.0, {"i1": {"tenue": True}}, confirmes)
        self.assertEqual((L[0]["confirme_par_min"], L[0]["tenu_par_min"]), (650, 650))
        c = x30.conclusion(L)
        self.assertFalse(c["atteignable"]); self.assertIn("650/min", c["texte"])

    def test_le_cas_de_sol_recherche_et_reference_par_identite(self):
        # (quatrième relecture de Sol) 700 tenu sous c1, puis le code changé : 750 saturé sous c2. La recherche de c2 ne
        # voit pas l'essai de c1 ; aucune référence « confirmée » sous c2 (pas de passage tenu de c2) ; sous c1, la
        # référence s'appuie sur son passage tenu à 700
        ess = [self.ess("w", 700, x30.TENU, ident="w-01-700", identite="c1"), self.ess("w", 750, x30.SATURE, ident="w-02-750", identite="c2")]
        self.assertEqual([l["id"] for l in x30.essais_de(ess, "w", "c2")], ["w-02-750"])
        self.assertIsNone(x30.reference_initiale(ess, "w", "c2", 700))
        self.assertIsNone(x30.reference_initiale(ess, "w", None, 700))
        r = x30.reference_initiale(ess, "w", "c1", 700)
        self.assertEqual((r["identite"], r["passages"], r["debit"]), ("c1", ["w-01-700"], 700))
        # une confirmation sans passage justificatif valide : refusée
        T, S = x30.TENU, x30.SATURE
        self.assertFalse(x30.confirmation_valide({"verdict": "confirme", "passages": []}, "c2"))
        bons = [("A", S, "a1", "b0"), ("B", T, "b1", "c2"), ("A", T, "a2", "b0"), ("B", T, "b2", "c2")]
        self.assertTrue(x30.confirmation_valide({"verdict": "confirme", "passages": bons}, "c2"))
        self.assertFalse(x30.confirmation_valide({"verdict": "confirme", "passages": bons}, "c1"))       # une autre identité
        mauvais = bons[:3] + [("B", T, "b2", "c9")]
        self.assertFalse(x30.confirmation_valide({"verdict": "confirme", "passages": mauvais}, "c2"))

    def test_identite_complete(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "config.json"), "w").write("{}")
        open(os.path.join(d, "model.safetensors"), "wb").write(b"x" * 10)
        e1 = x30.empreinte_modele(d)
        open(os.path.join(d, "model.safetensors"), "wb").write(b"x" * 11)            # d'autres poids : une autre empreinte
        self.assertNotEqual(e1, x30.empreinte_modele(d))
        a = x30.identite("cfg", "/m", e1, "c1")
        self.assertNotEqual(a, x30.identite("cfg", "/m", e1, "c2"))
        self.assertNotEqual(a, x30.identite("cfg", "/m", "autre", "c1"))
        self.assertNotEqual(a, x30.identite("cfg2", "/m", e1, "c1"))


class TestGrille(unittest.TestCase):
    def test_grille_initiale_valide_et_complete(self):
        sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
        import balayer
        g = balayer.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "x30-initiale.yaml"))
        c = g["configs"]
        self.assertEqual(c[0]["NOM"], "t-fp8x2-mtp3"); self.assertEqual(c[0]["depart"], 328)
        piles = {(x["N_INSTANCES"], x["MPS"], x["POIDS"], x["MTP_K"]) for x in c}
        for pile in ((2, 0, "fp8"), (2, 1, "fp8"), (3, 1, "w4a16"), (2, 1, "w4a16")):
            for k in (3, 4):
                self.assertIn((*pile, k), piles)
        self.assertIn((3, 0, "w4a16", 3), piles)                          # trois instances en 4 bits sans MPS
        self.assertTrue(any(x["MNS"] != 64 or x["MBT"] != 4096 for x in c))
        self.assertTrue(any(x["GRAPHES_MAX"] > 512 for x in c))
        self.assertTrue(any(x["API_SERVEURS"] == 2 for x in c))
        self.assertTrue(any(x["ASYNC"] == "oui" for x in c))
        for f in ("qualite-fp8.env", "qualite-w4a16.env", "exemple-w4x3-mps.env"):
            x30.lire_config(os.path.join(DEPOT, "pod", "atelier", "configs", f))

    def test_ajouter_refuse_un_nom_reutilise_avec_d_autres_reglages(self):
        d = tempfile.mkdtemp()
        env = {**os.environ, "W": d, "SEANCE": os.path.join(d, "seance"), "PYTHONPATH": DEPOT}
        g1 = os.path.join(d, "g1.yaml"); g2 = os.path.join(d, "g2.yaml")
        open(g1, "w").write("nom: a\nconfigs:\n  - {NOM: c1, MTP_K: 3}\n")
        open(g2, "w").write("nom: b\nconfigs:\n  - {NOM: c1, MTP_K: 4}\n")
        b = os.path.join(DEPOT, "pod", "atelier", "balayer.py")
        r = subprocess.run([sys.executable, b, "ajouter", g1], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, b, "ajouter", g2], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2); self.assertIn("déjà connue", r.stderr)
        open(g2, "w").write("nom: b\nconfigs:\n  - {NOM: c2, MTP_K: 4}\n  - {NOM: c2, MTP_K: 5}\n")
        r = subprocess.run([sys.executable, b, "ajouter", g2], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2); self.assertIn("en double", r.stderr)


class TestLocation(unittest.TestCase):
    def test_x30_20_dollars_fin_de_la_machine_et_garde(self):
        from charge.tests.test_louer_vast import FausseVast, louer, offre
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 12 * 3600)])
        e = {"GARDE_APRES_S": "1", "GARDE_PERIODE_S": "0.3", "GARDE_ATTENTE_S": "0.2"}
        t0 = time.time()
        r, maison = louer(api, "--seance", "x30", "--budget-min-min", "0", env_en_plus=e)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        m = json.load(open(f"{maison}/seances/essai-machine.json"))
        self.assertEqual(m["plafond_usd"], 20.0)
        self.assertLessEqual(t0 - 1, m["debut_facturation"])
        # 140 Go descendants (le venv de llm-compressor et les candidats de la porte 0 en plus) + 30 montants, le disque arrêté
        # 48 h, et les robots (1,50 $)
        self.assertAlmostEqual(m["reserve_trafic_usd"], 0.002 * 140 + 0.002 * 30 + 0.05 + 0.1333 * 180 * 48 / 720 + 1.50, places=3)
        self.assertAlmostEqual(m["fin_absolue"], m["debut_facturation"] + (20 - m["reserve_trafic_usd"]) / m["prix_h"] * 3600, delta=1.5)
        put = [q for q in api.requetes if q[0] == "PUT" and "/asks/" in q[1]][0][3]
        self.assertIn(f"FIN_ABSOLUE_EPOCH={m['fin_absolue']} ", put["onstart"])
        # ptrace demandé (py-spy refusé au diagnostic), à côté de /dev/shm ; noté dans le fichier de la location
        self.assertEqual(put["env"], "--shm-size=440g --cap-add=SYS_PTRACE --security-opt seccomp=unconfined")
        self.assertEqual(m["options_docker"], put["env"])
        self.assertIn(f"--location {maison}/seances/essai-machine.json", r.stdout)
        self.assertIn("x30-26b-mac.sh", r.stdout)
        self.assertTrue(os.path.exists(f"{maison}/seances/essai-garde.pid"))
        self.assertFalse([q for q in api.requetes if q[0] == "DELETE"])
        try:
            os.kill(int(open(f"{maison}/seances/essai-garde.pid").read()), 15)   # la garde de ce test, par son pid
        except (OSError, ValueError):
            pass

    def test_x30_capacites_refusees_puis_creation_sans_et_cloture_inchangee(self):
        from charge.tests.test_louer_vast import FausseVast, louer, offre
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 12 * 3600)]); api.refuse_env = True   # Vast refuse toute option Docker
        r, maison = louer(api, "--seance", "x30", "--budget-min-min", "0", env_en_plus={"GARDE_APRES_S": "1", "GARDE_PERIODE_S": "0.3"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        envs = [q[3].get("env") for q in api.requetes if q[0] == "PUT" and "/asks/" in q[1]]
        self.assertEqual(envs[0], "--shm-size=440g --cap-add=SYS_PTRACE --security-opt seccomp=unconfined")
        self.assertNotIn("--cap-add=SYS_PTRACE", " ".join(e or "" for e in envs[1:]))
        self.assertIn("création refusée avec --cap-add", r.stdout)
        try:
            os.kill(int(open(f"{maison}/seances/essai-garde.pid").read()), 15)
        except (OSError, ValueError):
            pass
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)])
        r, maison = louer(api, "--seance", "cloture", "--budget-min-min", "0", env_en_plus={"GARDE_APRES_S": "1", "GARDE_PERIODE_S": "0.3"})
        put = [q for q in api.requetes if q[0] == "PUT" and "/asks/" in q[1]][0][3]
        self.assertEqual(put["env"], "--shm-size=440g")                     # la clôture : rien de changé
        try:
            os.kill(int(open(f"{maison}/seances/essai-garde.pid").read()), 15)
        except (OSError, ValueError):
            pass

    def test_x30_prix_et_plafond_bornes(self):
        from charge.tests.test_louer_vast import FausseVast, louer, offre
        r, _ = louer(FausseVast([offre(9, 2.05, end_date=time.time() + 12 * 3600)]), "--seance", "x30", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout); self.assertIn("dépasse le plafond de 2.00 $/h", r.stdout)
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 12 * 3600)]), "--seance", "x30", "--plafond-seance", "21", "--chercher-seulement")
        self.assertNotEqual(r.returncode, 0); self.assertIn("20 $ au plus", r.stderr)
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 12 * 3600, inet_down_cost=0.005)]), "--seance", "x30", "--chercher-seulement")
        self.assertEqual(r.returncode, 3); self.assertIn("plus de 0.6 $", r.stdout)
        # l'offre doit tenir la location payée par le plafond, plus 1 h : 20 $ à 1,80 $/h, ≈ 9,3 h, refusée à 6 h
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 6 * 3600)]), "--seance", "x30", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout); self.assertIn("moins que les", r.stdout)
        # (23/11) 9 $ à 1,46 $/h, ≈ 3,9 h de location : une offre de 9,3 h passe, une de 4 h non
        r, _ = louer(FausseVast([offre(9, 1.46, end_date=time.time() + 9.3 * 3600)]), "--seance", "x30", "--plafond-seance", "9", "--budget-min-min", "175", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout)
        r, _ = louer(FausseVast([offre(9, 1.46, end_date=time.time() + 4 * 3600)]), "--seance", "x30", "--plafond-seance", "9", "--budget-min-min", "175", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout); self.assertIn("moins que les", r.stdout)
        # (relecture de Sol du 23/11) une offre sans fin connue est refusée, en recherche seule comme en location
        r, _ = louer(FausseVast([offre(9, 1.46, end_date=None)]), "--seance", "x30", "--plafond-seance", "9", "--budget-min-min", "175", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout); self.assertIn("ne dit pas jusqu'à quand", r.stdout)
        api = FausseVast([offre(9, 1.46, end_date=0)])
        r, _ = louer(api, "--seance", "x30", "--plafond-seance", "9", "--budget-min-min", "175")
        self.assertEqual(r.returncode, 3, r.stdout); self.assertFalse([q for q in api.requetes if q[0] == "PUT"])
        # sous 3 h, l'offre est écartée dès le filtre
        r, _ = louer(FausseVast([offre(9, 1.46, end_date=time.time() + 2 * 3600)]), "--seance", "x30", "--plafond-seance", "9", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout); self.assertIn("disponible encore 2.0 h", r.stdout)
        # la clôture n'a pas bougé : 6 $ et 90 Go descendants
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600, inet_down_cost=0.0037)]), "--seance", "cloture", "--chercher-seulement")
        self.assertEqual(r.returncode, 0, r.stdout)


TRACES = os.path.join(DEPOT, "banc", "traces-mps-18-11")


def balayeur():
    sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
    import balayer
    return balayer


class TestDebugMps(unittest.TestCase):
    """La séance debug-mps (18/11) : les corrections de l'atelier vues en vrai, les clés nouvelles, l'endurance, la grille."""

    def test_inf_du_rapport_classe_sature_sans_erreur(self):
        # vu en vrai dans l'atelier : un tour p95 ou un premier token « inf » (chaîne) faisait une TypeError
        self.assertEqual(x30.classer_essai(palier(t95="inf", kv_tenu=True), SAIN)["etat"], x30.SATURE)
        self.assertEqual(x30.classer_essai(palier(f99="inf", kv_tenu=True), SAIN)["etat"], x30.SATURE)
        self.assertEqual(x30.classer_essai(palier(t95=float("inf"), kv_tenu=True), SAIN)["etat"], x30.SATURE)

    def test_plantage_est_une_classe_et_arrete_la_recherche(self):
        c = x30.classer_essai(palier(kv_tenu=True), SAIN, service_change=True, plantage={"erreur": "illegal memory access"})
        self.assertEqual(c["etat"], x30.PLANTAGE)                     # jamais « service changé »
        self.assertIsNone(x30.suivant([(465, x30.PLANTAGE)], 465))

    def test_juger_plantage_identite_d_abord_puis_preuve_par_instance(self):
        # (relecture de Sol du 18/11, P0-3)
        av = {"identite": "i1", "pret": 100, "pids": {"modele": 11, "modele_2": 12, "routeur": 13}}
        fatale = {"erreur": "torch.AcceleratorError: CUDA error: an illegal memory access was encountered", "minute": 7.2}
        rien = {"erreur": None}
        tous = {"modele": True, "modele_2": True, "routeur": True}
        # 1. le service REMPLACÉ pendant l'essai : les anciens pids morts, même une erreur fatale dans l'ancien journal ⇒
        #    observation interrompue, jamais un plantage attribué à la configuration mesurée
        for ap in ({**av, "pret": 200, "pids": {"modele": 21, "modele_2": 22, "routeur": 23}}, {**av, "identite": "i2"}):
            j = x30.juger_plantage(av, ap, {"modele": False, "modele_2": False, "routeur": False}, {1: fatale, 2: rien}, {1: 137})
            self.assertEqual(j["etat"], "remplace")
        # 2. une instance DU SERVICE INITIAL morte avec une erreur fatale dans SON journal ⇒ plantage (de cette instance)
        j = x30.juger_plantage(av, dict(av), {**tous, "modele_2": False}, {1: rien, 2: fatale}, {})
        self.assertEqual((j["etat"], j["instances"]), ("plantage", [2]))
        # l'erreur fatale dans le journal d'une AUTRE instance ne prouve rien pour la morte
        j = x30.juger_plantage(av, dict(av), {**tous, "modele_2": False}, {1: fatale, 2: rien}, {})
        self.assertEqual(j["etat"], "mort_sans_preuve")
        # 3. morte, journal muet, mais code de sortie non nul ⇒ plantage ; code 0 ⇒ sans preuve
        self.assertEqual(x30.juger_plantage(av, dict(av), {**tous, "modele": False}, {1: rien, 2: rien}, {1: 137})["etat"], "plantage")
        self.assertEqual(x30.juger_plantage(av, dict(av), {**tous, "modele": False}, {1: rien, 2: rien}, {1: 0})["etat"], "mort_sans_preuve")
        # 4. personne de mort : rien, ou une erreur fatale sans mort (interrompu), ou le routeur mort (interrompu)
        self.assertEqual(x30.juger_plantage(av, dict(av), tous, {1: rien, 2: rien}, {})["etat"], "aucun")
        self.assertEqual(x30.juger_plantage(av, dict(av), tous, {1: fatale, 2: rien}, {})["etat"], "fatale_sans_mort")
        self.assertEqual(x30.juger_plantage(av, dict(av), {**tous, "routeur": False}, {1: rien, 2: rien}, {})["etat"], "routeur_mort")
        self.assertEqual([x30.instance_de(c) for c in ("modele", "modele_2", "modele_3", "routeur")], [1, 2, 3, None])

    def test_journaux_mps_copies_complets(self):
        # (relecture de Sol du 18/11, P0-2) plus de troncature à 300 lignes : tout le dossier du démon, en entier
        sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
        import banc_moteur
        d = tempfile.mkdtemp(); m = os.path.join(d, "mps", "mps-log"); e = os.path.join(d, "essai")
        os.makedirs(m); os.makedirs(e)
        open(os.path.join(m, "server.log"), "w").write("".join(f"[l{i}] premier défaut\n" if i == 0 else f"[l{i}] ligne\n" for i in range(5000)))
        open(os.path.join(m, "control.log"), "w").write("démarré\n")
        ancien = {k: os.environ.get(k) for k in ("MPS_DIR", "CUDA_MPS_LOG_DIRECTORY", "SMI_Q")}
        os.environ.update(MPS_DIR=os.path.join(d, "mps"), SMI_Q="true"); os.environ.pop("CUDA_MPS_LOG_DIRECTORY", None)
        try:
            banc_moteur.traces_carte(e, {})
        finally:
            for k, v in ancien.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        t = open(os.path.join(e, "mps-server.log")).read().splitlines()
        self.assertEqual(len(t), 5000); self.assertIn("premier défaut", t[0])
        self.assertTrue(os.path.exists(os.path.join(e, "mps-control.log")))

    def test_extrait_plantage_sur_les_traces_de_l_atelier(self):
        import datetime
        t0 = datetime.datetime(2026, 11, 18, 6, 36, 30).timestamp()
        e = x30.extrait_plantage(os.path.join(TRACES, "fp8x2-mps-mtp3-20261118-063630__service-2__vllm.log.txt"), t0)
        self.assertIn("illegal memory access", e["erreur"])
        self.assertEqual(e["heure"], "06:46:10"); self.assertAlmostEqual(e["minute"], 9.7, places=1)
        self.assertTrue(any("get_output" in x or "async_utils" in x for x in e["pile"]), e["pile"])
        self.assertIn("self.copy_event.synchronize()", e["lignes_de_code"])         # la ligne où l'erreur est vue
        e = x30.extrait_plantage(os.path.join(TRACES, "fp8x2-mps-hote1-20261118-101644__service-1__vllm.log.txt"))
        self.assertIn("exception finale absente", e["erreur"]); self.assertIn("gemma4.py", e["noyau_ou_operation"])
        self.assertIsNone(x30.extrait_plantage(os.path.join(TRACES, "absent.txt"))["erreur"])
        # une erreur FATALE pendant l'essai fait un plantage même si un processus survit ; une ligne ERROR ordinaire, non
        self.assertTrue(x30.erreur_fatale(x30.extrait_plantage(os.path.join(TRACES, "fp8x2-mps-mtp3-20261118-063630__service-2__vllm.log.txt"), t0)))
        self.assertTrue(x30.erreur_fatale(e))                                        # trace coupée : heure sans minute
        self.assertFalse(x30.erreur_fatale({"erreur": "Error in chat template rendering", "minute": 2.0}))
        self.assertFalse(x30.erreur_fatale({"erreur": "CUDA error: illegal memory access", "minute": -12.0}))   # avant l'essai

    def test_env_en_plus_liste_blanche(self):
        self.assertEqual(x30.env_en_plus("CUDA_LAUNCH_BLOCKING=1 TORCH_USE_CUDA_DSA=1"), {"CUDA_LAUNCH_BLOCKING": "1", "TORCH_USE_CUDA_DSA": "1"})
        for mauvais in ("HF_TOKEN=x", "CUDA_LAUNCH_BLOCKING", "CUDA_LAUNCH_BLOCKING=$(id)", "PATH=/tmp"):
            with self.assertRaises(x30.ErreurConfig, msg=mauvais):
                cfg(ENV_EN_PLUS=mauvais)
        self.assertEqual(cfg(ENV_EN_PLUS="CUDA_LAUNCH_BLOCKING=1")["ENV_EN_PLUS"], "CUDA_LAUNCH_BLOCKING=1")
        self.assertNotEqual(x30.empreinte(cfg()), x30.empreinte(cfg(ENV_EN_PLUS="CUDA_LAUNCH_BLOCKING=1")))   # l'identité change

    def test_sans_hote_aucun_connecteur_et_async_coupe(self):
        a = x30.args_instance(cfg(HOTE_GIO_TOTAL=0))
        self.assertNotIn("--kv-offloading-size", a); self.assertNotIn("--kv-offloading-backend", a)
        self.assertIn("--kv-offloading-size", x30.args_instance(cfg()))
        self.assertIn("--no-async-scheduling", x30.args_instance(cfg(ASYNC="non")))
        with self.assertRaises(x30.ErreurConfig):
            cfg(HOTE_GIO_TOTAL=-1)
        # vLLM 0.32 : --async-scheduling est un BooleanOptionalAction (vllm/engine/arg_utils.py l. 378-380 : « Creates
        # --no-<name> and --<name> flags ») ; la source locale, si elle est là, le confirme
        src = os.path.expanduser("~/.cache/agent-sous-charge/sources/vllm-v0.32.0/vllm/engine/arg_utils.py")
        if os.path.exists(src):
            t = open(src).read()
            self.assertIn("BooleanOptionalAction", t); self.assertIn("async_scheduling", t)

    def test_connecteur_lu_dans_le_journal(self):
        r = x30.connecteur(sorted(glob.glob(os.path.join(TRACES, "*.txt"))))
        self.assertTrue(r["present"]); self.assertEqual(r["lus"], 7)
        d = tempfile.mkdtemp(); f = os.path.join(d, "vllm.log")
        open(f, "w").write("INFO non-default args: {'kv_offloading_size': 0.0}\nERROR SchedulerOutput(kv_connector_metadata=null, kv_connector_stats=None)\n")
        self.assertFalse(x30.connecteur([f])["present"])            # 0.0 et null : aucun connecteur
        open(f, "a").write("INFO [factory.py:62] Creating v1 connector with name: SimpleCPUOffloadConnector\n")
        self.assertTrue(x30.connecteur([f])["present"])

    def test_verdict_endurance_et_sortie(self):
        v = x30.verdict_endurance(x30.TENU, None)
        self.assertEqual(v["verdict"], "tient"); self.assertIn("tient 15 min (renforce la piste", v["texte"]); self.assertNotIn("stable)", v["texte"].replace("stabilité", ""))
        p = {"erreur": "torch.AcceleratorError: CUDA error: an illegal memory access was encountered", "minute": 7.4, "noyau_ou_operation": "gemma4.py"}
        v = x30.verdict_endurance(x30.PLANTAGE, p)
        self.assertEqual((v["verdict"], v["minute"], v["noyau_ou_operation"]), ("plante", 7.4, "gemma4.py"))
        self.assertEqual(x30.verdict_endurance(x30.SATURE, None)["verdict"], "ne tient pas les critères")
        self.assertEqual(x30.verdict_endurance(x30.INTERROMPUE, None)["verdict"], "interrompu")
        d = tempfile.mkdtemp()
        lignes = [{"type": "essai", "id": "e1", "config": "mps-async-non", "identite": "i1", "debit": 465, "etat": x30.TENU, "mode": "endurance",
                   "endurance": x30.verdict_endurance(x30.TENU, None), "mps": 1, "n": 2, "mtp": 3},
                  {"type": "essai", "id": "e2", "config": "mps-hote0", "identite": "i2", "debit": 465, "etat": x30.PLANTAGE, "mode": "endurance",
                   "plantage": p, "endurance": x30.verdict_endurance(x30.PLANTAGE, p), "mps": 1, "n": 2, "mtp": 3}]
        open(os.path.join(d, "resultats.jsonl"), "w").write("".join(json.dumps(l) + "\n" for l in lignes))
        r = x30.resume(d, 1.9)
        self.assertEqual(r["lignes"], [])                               # l'endurance hors du tableau des débits
        t = x30.texte_resume(r)
        self.assertIn("tient 15 min (renforce la piste", t); self.assertIn("plante à la minute 7.4", t); self.assertIn("-- endurance", t)

    def test_grille_debug_mps_un_facteur_a_la_fois(self):
        b = balayeur()
        g = b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "debug-mps.yaml"))
        self.assertEqual((g["mode"], g["depart"]), ("endurance", 465))
        ref = x30.valider({"NOM": "ref", "N_INSTANCES": 2, "MPS": 1, "POIDS": "fp8", "MTP_K": 3})
        noms = [c["NOM"] for c in g["configs"]]
        self.assertEqual(noms[:3], ["mps-async-non", "mps-hote0", "mps-graphes-none"])   # l'ordre de Sol
        self.assertEqual(noms[-2:], ["mps-clb", "t-async-non"])                          # CUDA_LAUNCH_BLOCKING en dernier, puis le témoin
        diff = {c["NOM"]: {k for k in x30.CLES if k != "NOM" and c[k] != ref[k]} for c in g["configs"]}
        self.assertEqual(diff["mps-async-non"], {"ASYNC"}); self.assertEqual(diff["mps-hote0"], {"HOTE_GIO_TOTAL"})
        self.assertEqual(diff["mps-graphes-none"], {"ARGS_EN_PLUS"}); self.assertEqual(diff["mps-eager"], {"ARGS_EN_PLUS"})
        self.assertEqual(diff["mps-mtp1"], {"MTP_K"}); self.assertEqual(diff["mps-clb"], {"ENV_EN_PLUS"})
        self.assertEqual(diff["mps1-mtp3"], {"N_INSTANCES", "HOTE_GIO_TOTAL"})   # une instance ; sa part de carte (0,47) et son hôte (200) ceux d'une de la référence
        self.assertEqual(diff["t-async-non"], {"MPS", "ASYNC"})
        c = {x["NOM"]: x for x in g["configs"]}
        self.assertEqual(c["mps-eager"]["si_plante"], "mps-graphes-none"); self.assertEqual(c["t-async-non"]["si_tient"], "mps-async-non")
        self.assertIn('{"cudagraph_mode":"NONE"}', x30.args_instance({k: v for k, v in c["mps-graphes-none"].items() if k in x30.CLES}))
        self.assertIn("--enforce-eager", x30.args_instance({k: v for k, v in c["mps-eager"].items() if k in x30.CLES}))
        for x in g["configs"]:
            self.assertTrue(x30.place_memoire({k: v for k, v in x.items() if k in x30.CLES})["tient"], x["NOM"])
        # une condition doit viser une configuration PLUS HAUT de la grille, et seulement en endurance
        d = tempfile.mkdtemp(); f = os.path.join(d, "g.yaml")
        open(f, "w").write('{"nom": "x", "mode": "endurance", "configs": [{"NOM": "a", "si_plante": "b"}, {"NOM": "b"}]}')
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(f)
        open(f, "w").write('{"nom": "x", "configs": [{"NOM": "b"}, {"NOM": "a", "si_plante": "b"}]}')
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(f)

    def test_grille_mps_marlin(self):
        # (séance mps-marlin) --quantization-config permis, --quantization jamais
        self.assertIn("--quantization-config", x30.args_instance(cfg(ARGS_EN_PLUS="--quantization-config '{\"moe\":\"fp8_per_block\"}'")))
        for mauvais in ("--quantization fp8_per_tensor", "--quantization=fp8_per_block", "--moe-backend marlin --quantization fp8"):
            with self.assertRaises(x30.ErreurConfig, msg=mauvais):
                cfg(ARGS_EN_PLUS=mauvais)
        b = balayeur()
        g = b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "mps-marlin.yaml"))
        c = {x["NOM"]: x for x in g["configs"]}
        self.assertEqual(list(c), ["mps-marlin", "mps-fp8bloc", "mps-marlin-moteur", "t-marlin-moteur"])
        a = x30.args_instance({k: v for k, v in c["mps-marlin"].items() if k in x30.CLES})
        self.assertEqual(a[a.index("--moe-backend") + 1], "marlin"); self.assertNotIn("VLLM_MARLIN_INPUT_DTYPE", c["mps-marlin"]["ENV_EN_PLUS"])
        self.assertEqual((c["mps-marlin"]["MPS"], c["mps-marlin"]["MTP_K"], c["mps-marlin"]["POIDS"]), (1, 3, "fp8"))
        self.assertEqual(c["mps-fp8bloc"]["si_plante"], "mps-marlin"); self.assertEqual(c["mps-marlin-moteur"]["si_tient"], "mps-marlin")
        self.assertEqual((c["mps-marlin-moteur"]["mode"], c["mps-marlin-moteur"]["depart"]), ("moteur", 465))
        self.assertEqual((c["t-marlin-moteur"]["MPS"], c["t-marlin-moteur"]["mode"], c["t-marlin-moteur"]["depart"]), (0, "moteur", 465))
        # même identité de service : la recherche en moteur réutilise le service de l'endurance (pas de redémarrage)
        e = lambda n: x30.empreinte({k: v for k, v in c[n].items() if k in x30.CLES})   # noqa: E731
        self.assertEqual(e("mps-marlin"), e("mps-marlin-moteur"))
        fb = x30.args_instance({k: v for k, v in c["mps-fp8bloc"].items() if k in x30.CLES})
        self.assertEqual(fb[fb.index("--quantization-config") + 1], '{"moe":"fp8_per_block"}'); self.assertEqual(fb[fb.index("--moe-backend") + 1], "triton")
        # (vu en répétition) chaque configuration des grilles survit à l'aller-retour par le fichier .env de servir.sh :
        # « '{"moe":"fp8_per_block"}' » perdait sa dernière apostrophe (shlex : « No closing quotation »)
        d = tempfile.mkdtemp()
        for gr in ("mps-marlin.yaml", "debug-mps.yaml", "x30-initiale.yaml"):
            for x in b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", gr))["configs"]:
                cc = {k: v for k, v in x.items() if k in x30.CLES}
                f = os.path.join(d, x["NOM"] + ".env"); x30.ecrire_config(cc, f)
                self.assertEqual(x30.lire_config(f), x30.valider(cc), x["NOM"])
                self.assertEqual(x30.args_instance(x30.lire_config(f)), x30.args_instance(cc), x["NOM"])
        f = os.path.join(d, "main.env"); open(f, "w").write("NOM=m\nARGS_EN_PLUS='--enforce-eager --max-cudagraph-capture-size 64'\n")
        self.assertEqual(x30.lire_config(f)["ARGS_EN_PLUS"], "--enforce-eager --max-cudagraph-capture-size 64")   # écrit à la main
        # une condition doit viser une configuration d'endurance (la conditionnelle peut être d'un autre mode)
        f = os.path.join(d, "g.yaml")
        open(f, "w").write('{"nom": "x", "mode": "endurance", "configs": [{"NOM": "a", "mode": "moteur"}, {"NOM": "b", "si_tient": "a"}]}')
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(f)

    def test_grille_atelier_xn_criblage(self):
        # (atelier ×N, 19/11) un essai par levier au même débit, tous sous l'ancien runner, aucun héritage ; chaque ligne
        # de commande relue après écriture et lecture du fichier de configuration (leçon du JSON mangé par shlex)
        b = balayeur()
        g = b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "atelier-xn-criblage.yaml"))
        c = {x["NOM"]: x for x in g["configs"]}
        self.assertEqual(g["temoin"]["config"], "hf-reference")
        self.assertEqual(g["temoin"]["debit"], 535)
        d = tempfile.mkdtemp()
        empreintes = set()
        for x in g["configs"]:
            self.assertEqual((x["depart"], x["max_essais"]), (535, 1), x["NOM"])
            self.assertEqual(x30.env_en_plus(x["ENV_EN_PLUS"]).get("VLLM_USE_V2_MODEL_RUNNER"), "0", x["NOM"])
            cc = {k: v for k, v in x.items() if k in x30.CLES}
            empreintes.add(x30.empreinte(cc))
            f = os.path.join(d, x["NOM"] + ".env"); x30.ecrire_config(cc, f)
            self.assertEqual(x30.args_instance(x30.lire_config(f)), x30.args_instance(cc), x["NOM"])
        self.assertEqual(len(empreintes), len(c))   # neuf configurations distinctes
        a = lambda n: x30.args_instance({k: v for k, v in c[n].items() if k in x30.CLES})   # noqa: E731
        self.assertEqual(json.loads(a("hf-k5")[a("hf-k5").index("--speculative-config") + 1])["num_speculative_tokens"], 5)
        self.assertEqual(a("hf-kvfp8")[a("hf-kvfp8").index("--kv-cache-dtype") + 1], "fp8_e4m3")
        self.assertEqual(a("hf-chunk1024")[a("hf-chunk1024").index("--long-prefill-token-threshold") + 1], "1024")
        self.assertEqual(x30.env_en_plus(c["hf-mps75"]["ENV_EN_PLUS"])["CUDA_MPS_ACTIVE_THREAD_PERCENTAGE"], "75")

    def test_grille_mps_runner(self):
        # (séance mps-runner) runner V1 sous MPS, sans graphes en repli, une grosse instance sans MPS ; chaque ligne de
        # commande vérifiée sur le Mac avant de louer (l'essai sans graphes de mps-marlin perdu sur un JSON mangé par shlex)
        b = balayeur()
        g = b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "mps-runner.yaml"))
        c = {x["NOM"]: x for x in g["configs"]}
        self.assertEqual(list(c), ["mps-v1", "mps-v1-moteur", "mps-graphes-none", "une-instance"])
        self.assertEqual(x30.env_en_plus(c["mps-v1"]["ENV_EN_PLUS"]), {"VLLM_USE_V2_MODEL_RUNNER": "0"})
        e = lambda n: x30.empreinte({k: v for k, v in c[n].items() if k in x30.CLES})   # noqa: E731
        self.assertEqual(e("mps-v1"), e("mps-v1-moteur"))
        self.assertEqual(c["mps-v1-moteur"]["si_tient"], "mps-v1")
        self.assertNotIn("si_plante", c["mps-graphes-none"])   # joué même si mps-v1 est refusé au démarrage
        d = tempfile.mkdtemp()
        for x in g["configs"]:
            cc = {k: v for k, v in x.items() if k in x30.CLES}
            f = os.path.join(d, x["NOM"] + ".env"); x30.ecrire_config(cc, f)
            self.assertEqual(x30.args_instance(x30.lire_config(f)), x30.args_instance(cc), x["NOM"])
        a = x30.args_instance({k: v for k, v in c["mps-graphes-none"].items() if k in x30.CLES})
        self.assertEqual(json.loads(a[a.index("--compilation-config") + 1]), {"cudagraph_mode": "NONE"})
        u = x30.valider({k: v for k, v in c["une-instance"].items() if k in x30.CLES})
        self.assertEqual((u["N_INSTANCES"], u["MPS"], u["U_INSTANCE"]), (1, 0, 0.94))
        ui = x30.args_instance(u)
        self.assertEqual(ui[ui.index("--kv-offloading-size") + 1], "400")
        # le JSON que shlex aurait mangé est refusé dès la validation
        with self.assertRaises(x30.ErreurConfig):
            cfg(ARGS_EN_PLUS='--compilation-config {"cudagraph_mode":"NONE"}')

    def test_condition_si_plante_si_tient(self):
        b = balayeur()
        d = tempfile.mkdtemp(); ancien = b.RES
        b.RES = os.path.join(d, "resultats.jsonl")
        try:
            self.assertEqual(b.condition({"NOM": "x"}), (True, ""))
            self.assertFalse(b.condition({"NOM": "x", "si_plante": "a"})[0])          # a jamais jouée : sautée
            open(b.RES, "w").write(json.dumps({"type": "essai", "config": "a", "mode": "endurance", "etat": x30.PLANTAGE,
                                               "endurance": {"verdict": "plante"}}) + "\n")
            self.assertTrue(b.condition({"NOM": "x", "si_plante": "a"})[0])
            ok, pourquoi = b.condition({"NOM": "x", "si_tient": "a"})
            self.assertFalse(ok); self.assertIn("plante", pourquoi)
        finally:
            b.RES = ancien

    def test_clore_et_etat_relu(self):
        d = tempfile.mkdtemp()
        env = {**os.environ, "W": d, "SEANCE": os.path.join(d, "seance"), "PYTHONPATH": DEPOT}
        g = os.path.join(d, "g.yaml"); open(g, "w").write('{"nom": "g", "mode": "endurance", "configs": [{"NOM": "c1"}]}')
        bp = os.path.join(DEPOT, "pod", "atelier", "balayer.py")
        self.assertEqual(subprocess.run([sys.executable, bp, "ajouter", g], env=env, capture_output=True, text=True).returncode, 0)
        r = subprocess.run([sys.executable, bp, "clore", "c1", "plus utile"], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(open(os.path.join(d, "seance", "atelier", "balayage", "c1", "etat")).read().strip(), "saute")
        self.assertIn("close par le pilote : plus utile", open(os.path.join(d, "seance", "atelier", "balayage", "c1", "raison")).read())
        self.assertEqual(subprocess.run([sys.executable, bp, "clore", "inconnue", "x"], env=env, capture_output=True, text=True).returncode, 2)

    def test_balayeur_tue_ne_laisse_pas_d_enfant_orphelin(self):
        import signal
        d = tempfile.mkdtemp(); f = os.path.join(d, "enfant.pid")
        code = ("import os, signal, sys; sys.path.insert(0, sys.argv[1]); import balayer\n"
                "for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP): signal.signal(s, balayer._tuer_enfant)\n"
                "balayer.lancer(['bash', '-c', 'echo $$ > %s; exec sleep 60'], open(os.devnull, 'w'))\n" % f)
        p = subprocess.Popen([sys.executable, "-c", code, os.path.join(DEPOT, "pod", "atelier")], env={**os.environ, "W": d, "PYTHONPATH": DEPOT})
        for _ in range(100):
            if os.path.exists(f) and open(f).read().strip():
                break
            time.sleep(0.1)
        enfant = int(open(f).read())
        os.kill(p.pid, signal.SIGTERM)
        self.assertEqual(p.wait(timeout=10), 143)
        for _ in range(50):
            try:
                os.kill(enfant, 0)
            except OSError:
                break
            time.sleep(0.1)
        else:
            os.kill(enfant, signal.SIGKILL)   # (par son pid) le test ne laisse rien derrière lui
            self.fail("l'enfant du balayeur a survécu à sa mort")

    def test_location_debug_mps_5_dollars_sans_robots(self):
        from charge.tests.test_louer_vast import FausseVast, louer, offre
        api = FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)])
        r, maison = louer(api, "--seance", "debug-mps", "--budget-min-min", "0", env_en_plus={"GARDE_APRES_S": "1", "GARDE_PERIODE_S": "0.3"})
        try:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            m = json.load(open(f"{maison}/seances/essai-machine.json"))
            self.assertEqual(m["plafond_usd"], 5.0)
            # 90 Go descendants (ni venv de llm-compressor ni 4 bits) + 30 montants, le disque de 160 Go arrêté 48 h, AUCUN robot
            self.assertAlmostEqual(m["reserve_trafic_usd"], 0.002 * 90 + 0.002 * 30 + 0.05 + 0.1333 * 160 * 48 / 720, places=3)
            self.assertAlmostEqual(m["fin_absolue"], m["debut_facturation"] + (5 - m["reserve_trafic_usd"]) / m["prix_h"] * 3600, delta=1.5)
            put = [q for q in api.requetes if q[0] == "PUT" and "/asks/" in q[1]][0][3]
            self.assertEqual(put["disk"], 160); self.assertIn("--cap-add=SYS_PTRACE", put["env"])
            self.assertIn(f"FIN_ABSOLUE_EPOCH={m['fin_absolue']} ", put["onstart"])
            self.assertIn("x30-26b-mac.sh", r.stdout); self.assertIn("--debug-mps", r.stdout)
        finally:
            try:
                os.kill(int(open(f"{maison}/seances/essai-garde.pid").read()), 15)   # la garde de ce test, par son pid
            except (OSError, ValueError):
                pass
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 5 * 3600)]), "--seance", "debug-mps", "--plafond-seance", "6", "--chercher-seulement")
        self.assertNotEqual(r.returncode, 0); self.assertIn("5 $ au plus", r.stderr)
        r, _ = louer(FausseVast([offre(9, 1.80, end_date=time.time() + 2 * 3600)]), "--seance", "debug-mps", "--chercher-seulement")
        self.assertEqual(r.returncode, 3, r.stdout)                       # l'offre doit tenir 3 h


if __name__ == "__main__":
    unittest.main()
