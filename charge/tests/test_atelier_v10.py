"""L'outillage du protocole d'atelier v10 (banc/protocole-atelier-v10.md, § 7) : identité complète sur le contenu, vidage
du cache des préfixes, manifeste du trafic et ordre A/B/B/A, garde thermique, témoins d'ouverture et de clôture, coût du
disque conservé, mesures de vLLM en plus.

  python -m unittest charge.tests.test_atelier_v10 -v
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, DEPOT)
from charge import x30  # noqa: E402

FAUX_SMI = os.path.join(DEPOT, "pod", "a-sec-h100", "faux-smi-mps")


def cfg(**k):
    return x30.valider({"NOM": "essai", **k})


def ecrire(chemin, contenu, mode="w"):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, mode) as f:
        f.write(contenu)


def smi_q(env=None):
    return subprocess.run(["bash", FAUX_SMI, "-q", "-d", "PERFORMANCE,CLOCK,POWER,TEMPERATURE"], capture_output=True, text=True,
                          env={**os.environ, "W": tempfile.mkdtemp(), **(env or {})}).stdout


class TestIdentite(unittest.TestCase):
    def test_meme_taille_autre_contenu_autre_empreinte(self):
        # le défaut d'avant le 19/11 : noms et tailles seulement
        d = tempfile.mkdtemp()
        ecrire(os.path.join(d, "config.json"), "{}")
        ecrire(os.path.join(d, "model.safetensors"), "a" * 64)
        e1 = x30.empreinte_modele(d)
        time.sleep(0.01)
        ecrire(os.path.join(d, "model.safetensors"), "b" * 64)
        self.assertNotEqual(e1, x30.empreinte_modele(d))
        self.assertEqual(x30.empreinte_modele(os.path.join(d, "absent")), "")

    def test_cache_par_fichier_taille_et_date(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "poids.safetensors")
        ecrire(f, "x" * 1000)
        c = x30.CacheEmpreintes(os.path.join(d, "cache.json"))
        s1 = c.sha(f)
        c.ecrire()
        c2 = x30.CacheEmpreintes(os.path.join(d, "cache.json"))
        self.assertEqual(c2.sha(f), s1)
        self.assertEqual((c2.lus, c2.calcules), (1, 0))                    # relu du cache, pas recalculé
        st = os.stat(f)
        ecrire(f, "y" * 1000)
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 1))               # la date change : recalculé
        self.assertNotEqual(c2.sha(f), s1)
        self.assertEqual(c2.calcules, 1)

    def _machine(self):
        w = tempfile.mkdtemp()
        modele = os.path.join(w, "modele")
        ecrire(os.path.join(modele, "config.json"), '{"a": 1}')
        ecrire(os.path.join(modele, "model-00001.safetensors"), "poids")
        ecrire(os.path.join(modele, "tokenizer.json"), '{"t": 1}')
        ecrire(os.path.join(w, "adaptateur26", "adaptateur.safetensors"), "lora")
        mtp = os.path.join(w, "hf", "hub", "models--google--gemma-4-26B-A4B-it-assistant", "snapshots", x30.MTP_REVISION)
        ecrire(os.path.join(mtp, "model.safetensors"), "mtp")
        ecrire(os.path.join(w, "rejeu", "conversations.jsonl"), "{}\n")
        ecrire(os.path.join(w, "rejeu", "journal-enregistrement.jsonl"), "{}\n")
        depot = os.path.join(w, "depot")
        for s in ("charge", "pod", "mcp_banque"):
            ecrire(os.path.join(depot, s, "a.py"), s)
        ecrire(os.path.join(depot, "pod", "tool_chat_template_gemma4_outils_figes.jinja"), "{{ gabarit }}")
        return w, modele, depot

    def _id(self, w, modele, depot, **k):
        ancien = {x: os.environ.get(x) for x in ("W", "HF_HOME")}
        os.environ.update(W=w, HF_HOME=os.path.join(w, "hf"))
        try:
            return x30.identite_complete(modele, "c1", depot=depot, python_vllm=os.path.join(w, "absent"), smi=FAUX_SMI, **k)
        finally:
            for x, v in ancien.items():
                os.environ.pop(x, None) if v is None else os.environ.__setitem__(x, v)

    def test_identite_complete_chaque_composant_compte(self):
        w, modele, depot = self._machine()
        a = self._id(w, modele, depot)
        self.assertEqual(a["empreinte"], self._id(w, modele, depot)["empreinte"])   # rien de changé : la même
        self.assertEqual(set(a["composants"]), {"poids", "tokenizer", "adaptateur", "assistant_mtp", "gabarit", "trafic", "code",
                                                "dependances", "pilote"})
        self.assertEqual(a["detail"]["dependances"]["etat"], "indisponible")          # écrit tel quel
        self.assertEqual(a["detail"]["pilote"]["pilote"], "570.86.15 (faux)")
        self.assertIn("sans objet", a["detail"]["code"]["diff"]["etat"])             # pas de dépôt : git archive
        vus = {a["empreinte"]}
        for f, x in ((os.path.join(w, "adaptateur26", "adaptateur.safetensors"), "lora2"),
                     (os.path.join(w, "hf", "hub", "models--google--gemma-4-26B-A4B-it-assistant", "snapshots", x30.MTP_REVISION, "model.safetensors"), "mtp2"),
                     (os.path.join(depot, "pod", "tool_chat_template_gemma4_outils_figes.jinja"), "{{ autre }}"),
                     (os.path.join(w, "rejeu", "conversations.jsonl"), "[]\n"),
                     (os.path.join(depot, "charge", "a.py"), "retouche sur la machine"),
                     (os.path.join(modele, "tokenizer.json"), '{"t": 2}')):
            time.sleep(0.01)
            ecrire(f, x)
            e = self._id(w, modele, depot)["empreinte"]
            self.assertNotIn(e, vus, f)
            vus.add(e)
        self.assertGreater(self._id(w, modele, depot)["cache"]["relus"], 0)

    def test_cli_cle_qualite_egale_l_identite_du_service(self):
        # qualite_calme.sh (cle_qualite) et servir.sh (identite) : la même clé pour le même service
        w, modele, depot = self._machine()
        f = os.path.join(w, "c.env")
        x30.ecrire_config(cfg(NOM="q"), f)
        env = {**os.environ, "W": w, "HF_HOME": os.path.join(w, "hf"), "DEPOT": depot, "SMI_Q": FAUX_SMI, "PYTHONPATH": DEPOT}
        cle = subprocess.run([sys.executable, "-m", "charge.x30", "cle_qualite", f, modele, "c1"], capture_output=True, text=True, env=env, cwd=DEPOT).stdout.strip()
        ide = subprocess.run([sys.executable, "-m", "charge.x30", "identite_complete", modele, "--commit", "c1"], capture_output=True, text=True, env=env, cwd=DEPOT).stdout.strip()
        self.assertEqual(cle, x30.identite(x30.empreinte(cfg(NOM="q")), modele, ide, "c1"))
        self.assertEqual(len(ide), 16)


class TestArgs(unittest.TestCase):
    def test_mesures_de_vllm_en_plus(self):
        a = x30.args_instance(cfg())
        self.assertIn("--kv-cache-metrics", a)
        self.assertEqual(a[a.index("--per-request-spec-decode-metrics") + 1], "summary")
        a0 = x30.args_instance(cfg(MTP_K=0))                     # vLLM 0.32 refuse la mesure spéculative sans MTP
        self.assertIn("--kv-cache-metrics", a0)
        self.assertNotIn("--per-request-spec-decode-metrics", a0)
        self.assertNotIn("--kv-cache-metrics", x30.args_instance(cfg(OBS_VLLM=0)))
        self.assertNotEqual(x30.empreinte(cfg()), x30.empreinte(cfg(OBS_VLLM=0)))
        with self.assertRaises(x30.ErreurConfig):
            cfg(ARGS_EN_PLUS="--host 0.0.0.0")                     # les instances n'écoutent que 127.0.0.1


class TestConfirmation(unittest.TestCase):
    def test_abba(self):
        T, S, C, B = x30.TENU, x30.SATURE, x30.CHAUFFE, x30.BRIDE
        self.assertEqual(x30.ORDRE_CONFIRMATION, ("A", "B", "B", "A"))
        self.assertEqual(x30.decision_abab([("A", S), ("B", T), ("B", T), ("A", T)])["verdict"], "confirme")
        self.assertEqual(x30.decision_abab([("A", T), ("B", T), ("B", T), ("A", T)])["verdict"], "egalite")
        self.assertEqual(x30.decision_abab([("A", S), ("B", T), ("B", S), ("A", S)])["verdict"], "infirme")
        self.assertEqual(x30.decision_abab([("A", S), ("B", T), ("B", B), ("A", S)])["verdict"], "indecis")   # bridé : ambigu
        self.assertEqual(x30.decision_abab([("A", S), ("B", T), ("B", T)])["verdict"], "indecis")
        self.assertEqual(x30.decision_abab([("B", T), ("A", S), ("A", S), ("B", T)])["verdict"], "indecis")

    def test_bridage_rejoue_une_fois_a_la_meme_duree(self):
        self.assertEqual(x30.suivant([(400, x30.BRIDE)], 400), 400)
        self.assertIsNone(x30.suivant([(400, x30.BRIDE), (400, x30.BRIDE)], 400))
        self.assertNotIn(x30.BRIDE, x30.A_ALLONGER)
        self.assertIsNone(x30.plus_haut_tenu([(400, x30.BRIDE)])["tenu"])


def journal_trafic(n=6, decale=0, fenetre=(2, 4)):
    return [{"type": "conversation", "numero": k, "source": f"c{(k + decale) % 5}", "prevu": 1.5 * k, "scenario": "W1",
             "fenetre": 0 if fenetre[0] <= k < fenetre[1] else None} for k in range(n)]


class TestTrafic(unittest.TestCase):
    def test_manifeste_et_meme_trafic(self):
        a = x30.manifeste_trafic(journal_trafic(6), 7, 400, "s")
        self.assertEqual((a["n"], a["n_fenetre"]), (6, 2))
        b = x30.manifeste_trafic(journal_trafic(8, fenetre=(3, 5)), 7, 400, "s")   # chauffe plus longue : plus d'arrivées
        r = x30.meme_trafic(a, b)
        self.assertTrue(r["identique"]); self.assertEqual(r["commun"], 6); self.assertFalse(r["fenetre_identique"])
        self.assertFalse(x30.meme_trafic(a, x30.manifeste_trafic(journal_trafic(6, decale=1), 7, 400, "s"))["identique"])
        self.assertFalse(x30.meme_trafic(a, x30.manifeste_trafic(journal_trafic(6), 8, 400, "s"))["identique"])   # graine
        self.assertFalse(x30.meme_trafic(a, x30.manifeste_trafic(journal_trafic(6), 7, 400, "t"))["identique"])   # enregistrement
        self.assertFalse(x30.meme_trafic(a, None)["identique"])
        # vu en répétition à sec le 19/11 : le générateur part quelques dixièmes plus tard, toutes les heures décalées
        decale = [dict(l, prevu=l["prevu"] + 0.109) for l in journal_trafic(6)]
        self.assertTrue(x30.meme_trafic(a, x30.manifeste_trafic(decale, 7, 400, "s"))["identique"])
        autre_rythme = [dict(l, prevu=l["prevu"] * 1.1) for l in journal_trafic(6)]
        self.assertFalse(x30.meme_trafic(a, x30.manifeste_trafic(autre_rythme, 7, 400, "s"))["identique"])


class TestThermique(unittest.TestCase):
    def test_lecture_du_format_detaille(self):
        e = x30.echantillon_thermique(smi_q(), 10.0)
        self.assertEqual((e["pstate"], e["temp_c"], e["sm_mhz"], e["mem_mhz"], e["puissance_w"], e["limite_w"]), ("P0", 41.0, 1980.0, 2619.0, 312.5, 700.0))
        self.assertEqual(e["raisons"]["HW Thermal Slowdown"], "Not Active")
        self.assertEqual(e["raisons"]["HW Power Brake Slowdown"], "N/A")
        self.assertEqual(e["compteurs_us"]["SW Power Capping"], 1200.0)

    def test_juger(self):
        sain = [x30.echantillon_thermique(smi_q(), 10.0 + i) for i in range(4)]
        j = x30.juger_thermique(sain)
        self.assertEqual(j["etat"], "sain")
        self.assertEqual(j["champs_indisponibles"].get("HW Power Brake Slowdown"), "N/A")       # écrit tel quel
        bride = sain[:2] + [x30.echantillon_thermique(smi_q({"FAUX_SMI_BRIDAGE": "1"}), 12.0)] + sain[3:]
        jb = x30.juger_thermique(bride)
        self.assertEqual(jb["etat"], "bride"); self.assertTrue(any("HW Thermal Slowdown" in r for r in jb["raisons"]))
        self.assertEqual(x30.juger_thermique(bride, 13.0, 20.0)["etat"], "sain")                 # hors fenêtre : rien
        cap = [dict(e, raisons={**e["raisons"], "SW Power Cap": "Active"}) for e in sain]
        jc = x30.juger_thermique(cap)
        self.assertEqual(jc["etat"], "sain"); self.assertEqual(jc["sw_power_cap"]["part_active"], 1.0)   # noté, pas rejeté
        cpt = [dict(e, compteurs_us={**e["compteurs_us"], "HW Thermal Slowdown": 100.0 * i}) for i, e in enumerate(sain)]
        self.assertEqual(x30.juger_thermique(cpt)["etat"], "bride")                               # compteur qui monte
        self.assertEqual(x30.juger_thermique([{"t": 1, "erreur": "x"}])["etat"], "indisponible")

    def test_stabilisation_et_classe(self):
        f = lambda t, temp, sm: {"t": t, "temp_c": temp, "sm_mhz": sm}   # noqa: E731
        stable = [f(t, 60 + 0.01 * t, 1980) for t in range(0, 60, 5)]
        self.assertTrue(x30.stabilise(stable, 60, 60)["stable"])
        chauffe = [f(t, 40 + 0.3 * t, 1980) for t in range(0, 60, 5)]
        self.assertFalse(x30.stabilise(chauffe, 60, 60)["stable"])
        freq = [f(t, 60, 1980 if t < 30 else 1800) for t in range(0, 60, 5)]
        self.assertFalse(x30.stabilise(freq, 60, 60)["stable"])
        self.assertIsNone(x30.stabilise(stable[:2], 60, 60)["stable"])                           # pas assez : ne bloque rien
        v = {"etat": x30.TENU, "raisons": []}
        self.assertEqual(x30.appliquer_garde(v, {"etat": "bride", "raisons": ["HW Slowdown actif"]}, None)["etat"], x30.BRIDE)
        self.assertEqual(x30.appliquer_garde({"etat": x30.SATURE, "raisons": []}, {"etat": "bride", "raisons": ["x"]}, None)["etat"], x30.BRIDE)
        self.assertEqual(x30.appliquer_garde(v, {"etat": "sain"}, {"stable": False, "raison": "temp"})["etat"], x30.CHAUFFE)
        self.assertEqual(x30.appliquer_garde(v, {"etat": "indisponible"}, {"stable": None})["etat"], x30.TENU)
        self.assertEqual(x30.appliquer_garde({"etat": x30.PLANTAGE}, {"etat": "bride", "raisons": ["x"]}, None)["etat"], x30.PLANTAGE)

    def test_la_chauffe_attend_la_carte(self):
        from charge.moteur import carte_stable
        d = tempfile.mkdtemp()
        f = os.path.join(d, "s.json")
        self.assertTrue(carte_stable("")); self.assertTrue(carte_stable(f))                       # absent : ne retient rien
        json.dump({"t": time.time(), "stable": False}, open(f, "w"))
        self.assertFalse(carte_stable(f))
        json.dump({"t": time.time() - 60, "stable": False}, open(f, "w"))
        self.assertTrue(carte_stable(f))                                                           # vieux : l'échantillonneur est mort
        json.dump({"t": time.time(), "stable": None}, open(f, "w"))
        self.assertTrue(carte_stable(f))


class TestMesures(unittest.TestCase):
    def test_tokens_par_ms(self):
        L = [{"ms": 20.0, "gen_tok": 64, "gen_req": 16}, {"ms": 30.0, "gen_tok": 96, "gen_req": 24}, {"ms": 5, "gen_tok": 1, "factice": True}]
        r = x30.tokens_par_ms(L)
        self.assertEqual((r["pas"], r["tokens_par_ms"], r["tokens_emis_par_pas"], r["tokens_par_requete_et_par_pas"]), (2, 3.2, 80.0, 4.0))
        self.assertIsNone(x30.tokens_par_ms([])["tokens_par_ms"])

    def test_temoins(self):
        o = {"etat": "tenu", "tokens_par_ms": 3.0, "tour_p95_s": 5.0, "premier_token_p99_s": 1.0}
        self.assertFalse(x30.comparer_temoins(o, {**o, "tokens_par_ms": 3.1})["alerte"])
        r = x30.comparer_temoins(o, {**o, "tokens_par_ms": 2.8})
        self.assertTrue(r["alerte"]); self.assertAlmostEqual(r["ecarts"]["tokens_par_ms"], -0.0667, places=3)
        self.assertTrue(x30.comparer_temoins(o, {**o, "tour_p95_s": 5.4})["alerte"])             # la latence aussi
        self.assertTrue(x30.comparer_temoins(o, {**o, "etat": "sature"})["alerte"])
        self.assertTrue(x30.comparer_temoins(None, o)["alerte"])

    def test_cout_du_disque_conserve(self):
        c = x30.cout_disque_conserve(0.15, 180, 0, 24 * 3600)
        self.assertAlmostEqual(c["usd_par_jour"], 0.15 * 180 / 30, places=4)
        self.assertFalse(c["a_detruire"])                                                          # 0,90 $ en un jour
        self.assertTrue(x30.cout_disque_conserve(0.15, 180, 0, 2 * 24 * 3600)["a_detruire"])      # 1,80 $ : > réinstallation
        self.assertAlmostEqual(c["jours_avant_reinstallation"], 1.11, places=2)
        self.assertEqual(x30.cout_disque_conserve(None, 180, 0, 3600)["tarif"], "inconnu")


class _FauxVllm(http.server.BaseHTTPRequestHandler):
    etat = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        e = self.server.etat
        corps = f'vllm:num_requests_running{{engine="0"}} {e["en_cours"]}\nvllm:num_requests_waiting{{engine="0"}} 0\n'.encode()
        e["en_cours"] = max(0, e["en_cours"] - 1)
        self.send_response(200); self.end_headers(); self.wfile.write(corps)

    def do_POST(self):
        e = self.server.etat
        if not e["dev"]:
            self.send_response(404); self.end_headers(); return
        e["appels"] += 1
        ok = e["appels"] > e["refus"]
        corps = json.dumps({"success": ok}).encode()
        e["chemin"] = self.path
        self.send_response(200); self.end_headers(); self.wfile.write(corps)


def serveur(**etat):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FauxVllm)
    s.etat = {"en_cours": 0, "dev": True, "appels": 0, "refus": 0, **etat}
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_address[1]}"


class TestVidage(unittest.TestCase):
    def test_drainage_puis_vidage_reessaye(self):
        s, u = serveur(en_cours=2, refus=2)                         # deux requêtes à finir, puis deux « success: false »
        try:
            r = x30.vider_cache([u], drainage_max_s=20, pause_s=0.05)
        finally:
            s.shutdown()
        self.assertTrue(r["ok"])
        x = r["instances"][u]
        self.assertEqual(x["tentatives"], 3); self.assertIsNotNone(x["drainage_s"])
        self.assertEqual(s.etat["chemin"], "/reset_prefix_cache?reset_external=true")

    def test_sans_mode_developpement_refuse(self):
        s, u = serveur(dev=False)
        try:
            r = x30.vider_cache([u], drainage_max_s=5, pause_s=0.05)
        finally:
            s.shutdown()
        self.assertFalse(r["ok"]); self.assertIn("VLLM_SERVER_DEV_MODE", r["instances"][u]["raison"])

    def test_deux_instances_une_seule_en_echec(self):
        s1, u1 = serveur(); s2, u2 = serveur(refus=99)
        try:
            r = x30.vider_cache([u1, u2], drainage_max_s=5, essais=3, pause_s=0.05)
        finally:
            s1.shutdown(); s2.shutdown()
        self.assertFalse(r["ok"]); self.assertTrue(r["instances"][u1]["succes"]); self.assertFalse(r["instances"][u2]["succes"])


class TestTemoinsBalayage(unittest.TestCase):
    """balayer.py : le témoin d'ouverture puis de clôture, au même débit et à la même graine ; l'alerte à plus de 5 %."""

    def setUp(self):
        sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
        import balayer
        self.b = balayer
        self.s = tempfile.mkdtemp()
        self.sauve = {k: getattr(balayer, k) for k in ("SEANCE", "AT", "GRILLES", "RES", "servir", "essai", "arreter_service")}
        balayer.SEANCE, balayer.AT = self.s, os.path.join(self.s, "atelier")
        balayer.GRILLES, balayer.RES = os.path.join(balayer.AT, "grilles"), os.path.join(balayer.AT, "resultats.jsonl")
        os.makedirs(balayer.GRILLES)
        json.dump({"fin_seance": time.time() + 7200}, open(os.path.join(self.s, "echeance.json"), "w"))
        self.joues = []
        self.tpm = [3.0, 2.7]

        def faux_essai(gnom, c, debit, mode, base, nsys_s=0, suffixe="", graine=None, long=False):
            d = os.path.join(balayer.AT, "essais", f"{c['NOM']}{suffixe}")
            os.makedirs(d, exist_ok=True)
            json.dump(x30.manifeste_trafic(journal_trafic(6), graine, debit, "s"), open(os.path.join(d, "trafic.json"), "w"))
            self.joues.append((c["NOM"], debit, suffixe, graine))
            l = {"type": "essai", "id": f"{c['NOM']}-01-{debit}{suffixe}", "config": c["NOM"], "debit": debit, "etat": "tenu",
                 "temoin": suffixe[len("-temoin-"):] if suffixe.startswith("-temoin-") else None, "dossier": d, "identite": "i1",
                 "tokens_par_ms": self.tpm[len(self.joues) - 1], "tour_p95_s": 5.0, "premier_token_p99_s": 1.0, "t": int(time.time())}
            balayer.ecrire(l)
            return l
        balayer.servir = lambda c: (0, "ok")
        balayer.arreter_service = lambda: None
        balayer.essai = faux_essai

    def tearDown(self):
        for k, v in self.sauve.items():
            setattr(self.b, k, v)

    def grille(self, temoin):
        g = os.path.join(self.s, "g.json")
        json.dump({"nom": "g", "configs": [{"NOM": "t1", "MTP_K": 3}, {"NOM": "c2", "MPS": 1}], **({"temoin": temoin} if temoin else {})}, open(g, "w"))
        return g

    def test_grille_temoin_valide(self):
        with self.assertRaises(x30.ErreurConfig):
            self.b.charger_grille(self.grille({"config": "inconnue", "debit": 400}))
        with self.assertRaises(x30.ErreurConfig):
            self.b.charger_grille(self.grille({"config": "t1", "debit": "vite"}))
        self.assertEqual(self.b.charger_grille(self.grille({"config": "t1", "debit": 400}))["temoin"]["debit"], 400)

    def test_ouverture_cloture_meme_debit_meme_graine_alerte(self):
        self.b.ajouter(self.grille({"config": "t1", "debit": 400, "reference": {"tokens_par_ms": 3.05, "tour_p95_s": 5.0, "premier_token_p99_s": 1.0}}))
        self.assertEqual(self.b.reserve_cloture_s(), 0)                 # rien à réserver avant l'ouverture
        self.b.jouer_temoin("ouverture")
        o = self.b.temoins_joues("ouverture")[-1]
        self.assertFalse(o["comparaison"]["alerte"])                    # 3,0 contre 3,05 : sous 5 %
        self.b.ecrire({"type": "essai", "id": "c2-01-400", "config": "c2", "debit": 400, "etat": "tenu", "t": int(time.time()) + 1})
        self.assertGreater(self.b.reserve_cloture_s(), 0)                # une mesure après l'ouverture : la clôture est due
        time.sleep(1.1)
        self.b.jouer_temoin("cloture")
        c = self.b.temoins_joues("cloture")[-1]
        self.assertTrue(c["comparaison"]["alerte"])                     # 2,7 contre 3,0 : −10 %
        self.assertTrue(c["trafic"]["identique"])
        self.assertEqual(self.b.reserve_cloture_s(), 0)
        (n1, d1, s1, g1), (n2, d2, s2, g2) = self.joues
        self.assertEqual((n1, d1, g1), (n2, d2, g2)); self.assertEqual((s1, s2), ("-temoin-ouverture", "-temoin-cloture"))
        self.assertTrue(x30.est_temoin({"id": "t1-01-400-temoin-cloture"}))
        self.assertEqual(x30.essais_de(self.b.resultats(), "t1", "i1"), [])   # jamais compté dans la recherche
        r = x30.resume(self.b.AT, 1.9)
        self.assertEqual([t["moment"] for t in r["temoins"]], ["ouverture", "cloture"])
        self.assertIn("ALERTE", x30.texte_resume(r))


if __name__ == "__main__":
    unittest.main()


class TestControleTexte(unittest.TestCase):
    """(relecture de Sol de l'atelier ×N, P0) le contrôle du texte sur chaque instance, une à une puis sous concurrence."""

    def serveur(self, repondre):
        import http.server
        import threading

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self._json({"data": [{"id": "m"}]})

            def do_POST(self):
                q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][0]["content"]
                self._json({"choices": [{"message": {"content": repondre(q)}}]})

            def _json(self, d):
                b = json.dumps(d).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        class S(http.server.ThreadingHTTPServer):
            request_queue_size = 128   # 24 demandes en concurrence : la file de 5 par défaut en refusait parfois une (vu le 19/11)

        s = S(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.shutdown)
        return f"http://127.0.0.1:{s.server_address[1]}"

    @staticmethod
    def juste(q):
        return "ORANGE-47" if "code secret" in q else "5" if "2 + 3" in q else "42" if "7 × 6" in q else "6"

    def test_tout_juste(self):
        r = x30.controle_texte([self.serveur(self.juste), self.serveur(self.juste)])
        self.assertTrue(r["ok"]); self.assertEqual(r["justes"], r["total"]); self.assertEqual(r["total"], 2 * 4 * 3)

    def test_calcul_faux_bloque(self):
        r = x30.controle_texte([self.serveur(self.juste), self.serveur(lambda q: "<unused49><unused49>")])
        self.assertFalse(r["ok"])

    def test_long_refuse_partout_bloque(self):
        # (relecture de Sol de l'atelier SGLang et 4 bits, P0) le contexte long est bloquant, même faux partout
        f = lambda q: "Je ne peux pas." if "code secret" in q else self.juste(q)   # noqa: E731
        r = x30.controle_texte([self.serveur(f), self.serveur(f)])
        self.assertFalse(r["ok"]); self.assertIn("bloquant", r["long"])

    def test_long_incoherent_bloque(self):
        f = lambda q: "Je ne peux pas." if "code secret" in q else self.juste(q)   # noqa: E731
        r = x30.controle_texte([self.serveur(self.juste), self.serveur(f)])
        self.assertFalse(r["ok"]); self.assertTrue(r["long"].startswith("INCOHÉRENT"))

    def test_charabia_avec_les_bons_nombres_bloque(self):
        # (Sol) « 5 42 6 du charabia » passait (ok, 9/12) : chaque réponse doit être EXACTE
        r = x30.controle_texte([self.serveur(lambda q: "5 42 6 du charabia sans réponse au contexte long")])
        self.assertFalse(r["ok"]); self.assertEqual(r["justes"], 0)
        for attendu, t, bon in (("5", "5", True), ("5", "La réponse est 5.", True), ("5", "**5**", True), ("5", "5 42 6", False),
                                ("5", "15", False), ("5", "5 " + "x" * 60, False), ("ORANGE-47", "ORANGE-47", True),
                                ("ORANGE-47", "**orange 47**", True), ("ORANGE-47", "Le code est ORANGE-47.", False),
                                ("ORANGE-47", "ORANGE-48", False), ("6", "ERREUR URLError: 6", False),
                                # (seconde relecture de Sol) le signe compte, et aucun texte après le nombre
                                ("5", "-5", False), ("42", "-42", False), ("6", "-6", False), ("5", "5 du charabia", False),
                                ("5", "La réponse est : 5 !", True), ("42", "= 42", True), ("6", "6\n", True)):
            self.assertEqual(x30.reponse_juste(attendu, t), bon, (attendu, t))

    def test_signes_negatifs_bloquent(self):
        # (seconde relecture de Sol) « -5 », « -42 », « -6 », « ORANGE-47 » donnaient ok, 12/12
        f = lambda q: "ORANGE-47" if "code secret" in q else "-5" if "2 + 3" in q else "-42" if "7 × 6" in q else "-6"   # noqa: E731
        r = x30.controle_texte([self.serveur(f)])
        self.assertFalse(r["ok"])
        self.assertFalse(any(x["juste"] for x in r["reponses"] if x["question"] != "long"))   # aucun calcul compté juste
        r = x30.controle_texte([self.serveur(lambda q: "ORANGE-47" if "code secret" in q else "5 du charabia")])
        self.assertFalse(r["ok"])


# ------------------------------------------------------------------------------------------- atelier ×N, 19/11 : les corrections
POD = os.path.join(DEPOT, "pod")
ATELIER = os.path.join(POD, "atelier")


def meminfo(d, total_kio, dispo_kio):
    f = os.path.join(d, "meminfo")
    ecrire(f, f"MemTotal:       {total_kio} kB\nMemFree:        1 kB\nMemAvailable:   {dispo_kio} kB\nShmem:          5 kB\n")
    return f


def banc_moteur(w, d, **env):
    return subprocess.run([sys.executable, os.path.join(ATELIER, "banc_moteur.py"), "--debit", "60", "--dossier", d],
                          env={**os.environ, "W": w, "SEANCE": os.path.join(w, "seance"), "SMI_Q": FAUX_SMI, "X30_THERMIQUE_S": "0.2",
                               "PYTHONPATH": DEPOT, "X30_DRAINAGE_MAX_S": "2", **env}, capture_output=True, text=True, timeout=120)


def seance_banc(u, **service):
    w = tempfile.mkdtemp()
    at = os.path.join(w, "seance", "atelier")
    os.makedirs(at)
    ecrire(os.path.join(at, "service.json"), json.dumps({"etat": "pret", "nom": "t", "empreinte": "e", "config": {"N_INSTANCES": 1},
                                                          "instances": [u], "pids": {}, "dossier": w, "pret": 1, **service}))
    return w, at, os.path.join(at, "essais", "e1")


class TestEtatDepart(unittest.TestCase):
    """L'effet d'ordre de l'A/B/B/A (§ 5 du rapport) : l'état de départ vérifié avant chaque essai."""

    def test_memoire_hote(self):
        d = tempfile.mkdtemp()
        m = x30.memoire_hote(meminfo(d, 1000, 600))
        self.assertTrue(m["mesurable"]); self.assertEqual((m["utilise_kio"], m["shmem_kio"]), (400, 5))
        self.assertFalse(x30.memoire_hote(os.path.join(d, "absent"))["mesurable"])        # le Mac : dit, jamais bloquant seul

    def test_processus_de_charge_seulement_ceux_de_la_seance_et_jamais_moi(self):
        ps = ("  10     1    10 /usr/bin/python balayer.py tourner\n"
              "  11    10    11 /w/venv-tau/bin/python /w/a/pod/atelier/banc_moteur.py --dossier /w/seance/atelier/essais/x\n"
              "  12     1    12 /w/venv-tau/bin/python -m charge.moteur_multi --sortie /w/seance/atelier/essais/precedent\n"
              "  13     1    13 /w/venv-tau/bin/python -m charge.moteur_multi --sortie /ailleurs/essais/y\n"
              "  14     1    14 /w/venv-tau/bin/python -m charge.collecte --sortie /w/seance/atelier/collecte\n")
        p = x30.processus_de_charge("/w/seance/atelier", moi=11, sortie_ps=ps)
        self.assertEqual([x["pid"] for x in p], [12])                                     # ni moi, ni une autre séance, ni la collecte

    def test_membres_d_un_groupe_note(self):
        ps = ("  20     1    20 /w/venv-tau/bin/python -m charge.moteur_multi --sortie /w/seance/atelier/essais/e\n"
              "  21    20    20 /w/venv-tau/bin/python -c from multiprocessing.spawn import spawn_main; spawn_main() --multiprocessing-fork\n"
              "  30     1    30 /w/venv/bin/python -m vllm.entrypoints.openai.api_server\n"
              "  31    30    30 /w/venv/bin/python -c from multiprocessing.spawn import spawn_main; spawn_main() --multiprocessing-fork\n")
        env = {21: "PATH=/bin\x00X30_GENERATEUR_ESSAI=/w/seance/atelier/essais/e\x00", 31: "PATH=/bin\x00"}
        m = x30.membres_de_charge(20, "/w/seance/atelier/essais/e", ps, environ=lambda p: env.get(p, ""))
        self.assertEqual([x["pid"] for x in m], [20, 21])                                  # le pilote et son travailleur « spawn »
        self.assertEqual(x30.membres_de_charge(30, "/w/seance/atelier/essais/e", ps, environ=lambda p: env.get(p, "")), [])   # repris par vLLM

    def test_juger(self):
        h = lambda u: {"mesurable": True, "utilise_kio": int(u * 1024 * 1024)}   # noqa: E731
        ok = x30.juger_depart([], None, {"u": {"en_cours": 0, "en_file": 0}}, {"ok": True}, h(100), h(99), h(20), h(19))
        self.assertTrue(ok["ok"]); self.assertEqual(ok["hote_ecarts_gio"], {"depuis_le_service_pret": 1.0, "repos_depuis_le_premier": 1.0})
        r = x30.juger_depart([{"pid": 12, "commande": "charge.moteur_multi"}], None, None, None, None, None, None, None)
        self.assertFalse(r["ok"]); self.assertIn("processus de charge", r["raisons"][0])
        r = x30.juger_depart([], {"pgid": 7, "vivant": True, "essai": "e"}, None, None, None, None, None, None)
        self.assertIn("générateur de l'essai précédent", r["raisons"][0])
        r = x30.juger_depart([], None, {"u": {"en_cours": 3, "en_file": 1}}, {"ok": True}, None, None, None, None)
        self.assertIn("3 requêtes en cours et 1 en file", r["raisons"][0]); self.assertEqual(len(r["notes"]), 2)
        r = x30.juger_depart([], None, {}, {"ok": True}, h(110), h(100), h(20), h(19))
        self.assertFalse(r["ok"]); self.assertIn("(depuis le service pret : +10.0 Gio", r["raisons"][0])
        r = x30.juger_depart([], None, {}, {"ok": True}, h(100), h(100), h(30), h(19))      # la carte libre plus pleine qu'au début
        self.assertIn("repos depuis le premier : +11.0 Gio", r["raisons"][0])
        self.assertTrue(x30.juger_depart([], None, {}, {"ok": True}, h(110), h(100), h(20), h(19), tolerance_gio=12)["ok"])

    def test_requetes_en_cours(self):
        s, u = serveur(en_cours=0)
        try:
            r = x30.requetes_en_cours([u, "http://127.0.0.1:9"], delai_s=2)
        finally:
            s.shutdown()
        self.assertEqual((r[u]["en_cours"], r[u]["en_file"]), (0, 0)); self.assertIn("erreur", r["http://127.0.0.1:9"])

    def test_banc_un_generateur_precedent_vivant_interrompt_et_est_arrete_par_son_groupe(self):
        s, u = serveur()
        self.addCleanup(s.shutdown)
        # le générateur d'un banc mort sans finir (hors du dossier de la séance : seul son groupe noté le désigne)
        vieux = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "charge.moteur_multi"], start_new_session=True)
        self.addCleanup(vieux.kill)
        autre = subprocess.Popen(["sleep", "60"], start_new_session=True)                 # un groupe étranger : jamais touché
        self.addCleanup(autre.kill)
        w, at, d = seance_banc(u)
        ecrire(os.path.join(at, "generateur.json"), json.dumps({"pgid": vieux.pid, "essai": "precedent"}))
        time.sleep(0.5)
        r = banc_moteur(w, d)
        self.assertEqual(r.returncode, 0, r.stderr)
        e = json.load(open(os.path.join(d, "essai.json")))
        self.assertEqual(e["etat"], x30.INTERROMPUE)
        self.assertIn("générateur de l'essai précédent vit encore", " ".join(e["raisons"]))
        vieux.wait(timeout=20)                                                             # arrêté par son groupe (noté), pas par motif
        self.assertTrue(e["etat_depart"]["generateur_precedent"]["arrete_maintenant"])
        self.assertEqual(s.etat["appels"], 0)                                              # rien n'est mesuré, même pas le vidage
        # un numéro de groupe repris par un groupe étranger : rien d'arrêté, rien à interrompre
        ecrire(os.path.join(at, "generateur.json"), json.dumps({"pgid": autre.pid, "essai": "precedent"}))
        self.assertEqual(x30.membres_de_charge(autre.pid), [])
        self.assertIsNone(autre.poll())

    def test_banc_un_processus_de_charge_de_la_seance_interrompt(self):
        s, u = serveur()
        self.addCleanup(s.shutdown)
        w, at, d = seance_banc(u)
        reste = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "charge.moteur_multi", "--sortie", os.path.join(at, "essais", "precedent")])
        self.addCleanup(reste.kill)
        r = banc_moteur(w, d)
        e = json.load(open(os.path.join(d, "essai.json")))
        self.assertEqual(e["etat"], x30.INTERROMPUE, r.stderr)
        self.assertEqual([p["pid"] for p in e["etat_depart"]["processus"]], [reste.pid])
        self.assertIsNone(reste.poll())                                                    # lu, jamais tué par motif

    def test_banc_memoire_de_l_hote_non_revenue_interrompt_apres_le_vidage(self):
        s, u = serveur()
        self.addCleanup(s.shutdown)
        mi = meminfo(tempfile.mkdtemp(), 1000 * 1024 * 1024, 900 * 1024 * 1024)            # 100 Gio utilisés maintenant
        w, at, d = seance_banc(u, memoire_hote={"pret": {"mesurable": True, "utilise_kio": 90 * 1024 * 1024}})   # 90 au service prêt
        banc_moteur(w, d, X30_MEMINFO=mi)
        e = json.load(open(os.path.join(d, "essai.json")))
        self.assertEqual(e["etat"], x30.INTERROMPUE)
        self.assertIn("mémoire de l'hôte non revenue", " ".join(e["raisons"]))
        self.assertTrue(e["vidage_cache"]["ok"]); self.assertEqual(e["etat_depart"]["requetes"][u]["en_cours"], 0)
        self.assertTrue(os.path.exists(os.path.join(d, "etat-depart.json")))


class _Balayage(unittest.TestCase):
    """balayer.py sur une séance en dossier temporaire ; les fonctions qui lancent un processus remplacées."""
    MOQUES = ("SEANCE", "AT", "GRILLES", "RES", "servir", "essai", "arreter_service", "lancer")

    def setUp(self):
        sys.path.insert(0, ATELIER)
        import balayer
        self.b = balayer
        self.sauve = {k: getattr(balayer, k) for k in self.MOQUES}
        self.s = tempfile.mkdtemp()
        balayer.SEANCE, balayer.AT = self.s, os.path.join(self.s, "atelier")
        balayer.GRILLES, balayer.RES = os.path.join(balayer.AT, "grilles"), os.path.join(balayer.AT, "resultats.jsonl")
        os.makedirs(os.path.join(balayer.AT, "configs"))
        os.makedirs(balayer.GRILLES)
        json.dump({"fin_seance": time.time() + 7200}, open(os.path.join(self.s, "echeance.json"), "w"))
        json.dump({"identite": "i1"}, open(os.path.join(balayer.AT, "service.json"), "w"))
        self.evts = []
        balayer.ARRETE_APRES.clear()
        balayer.servir = lambda c: (self.evts.append(("servir", c["NOM"])), (0, "ok"))[1]
        self.sauve_env = {k: os.environ.get(k) for k in ("X30_PAIRES_AA", "X30_REDEMARRER_APRES_SATURE")}

    def tearDown(self):
        for k, v in self.sauve.items():
            setattr(self.b, k, v)
        for k, v in self.sauve_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def ajouter(self, g):
        f = os.path.join(self.s, "g.json")
        json.dump(g, open(f, "w"))
        return self.b.ajouter(f)


class TestRedemarrageApresSature(_Balayage):
    """« déjà servi (même empreinte) » vu en séance après deux saturations : un essai saturé arrête le service."""

    def setUp(self):
        super().setUp()
        self.issues = []
        self.cmds = []

        def faux_lancer(cmd, log, env=None):
            if cmd[-1] == "arreter":
                self.evts.append(("arreter",)); return 0
            d = cmd[cmd.index("--dossier") + 1]
            self.cmds.append(cmd)
            etat, propre = self.issues.pop(0)
            os.makedirs(d, exist_ok=True)
            json.dump({"etat": etat, "raisons": [], "palier": {"tour_p95_s": 20.0 if etat == "sature" else 5.0},
                       "service_mesure": {"apres": {"identite": "i1", "pret": len(self.evts)}},
                       "etat_depart": {"ok": propre, "raisons": [] if propre else ["processus de charge"]}}, open(os.path.join(d, "essai.json"), "w"))
            self.evts.append(("essai", etat))
            return 0
        self.b.lancer = faux_lancer

    def test_sature_arrete_le_service_tenu_non(self):
        self.ajouter({"nom": "g", "depart": 60, "configs": [{"NOM": "s1", "max_essais": 2}]})
        self.issues = [("tenu", True), ("sature", True)]
        self.assertEqual(self.b._tourner(False, False), "fini")
        self.assertEqual(self.evts, [("servir", "s1"), ("essai", "tenu"), ("servir", "s1"), ("essai", "sature"), ("arreter",)])
        ls = [l for l in self.b.resultats() if l.get("type") == "essai"]
        self.assertEqual([l["redemarre_apres"] for l in ls], [False, True])

    def test_deux_saturations_deux_services_neufs(self):
        self.ajouter({"nom": "g", "depart": 60, "configs": [{"NOM": "s1", "max_essais": 2}]})
        self.issues = [("sature", True), ("sature", True)]
        self.b._tourner(False, False)
        self.assertEqual(self.evts, [("servir", "s1"), ("essai", "sature"), ("arreter",)] * 2)

    def test_depart_non_propre_arrete_et_ne_rejoue_pas_plus_long(self):
        self.ajouter({"nom": "g", "depart": 60, "configs": [{"NOM": "s1", "max_essais": 2}]})
        self.issues = [("observation_interrompue", False), ("tenu", True)]
        self.b._tourner(False, False)
        self.assertEqual(self.evts[:3], [("servir", "s1"), ("essai", "observation_interrompue"), ("arreter",)])
        self.assertNotIn("--fenetre-s", self.cmds[1])                                       # pas « rejoué plus long » : rien n'était mesuré
        self.assertEqual([l["depart_propre"] for l in self.b.resultats() if l.get("type") == "essai"], [False, True])

    def test_option_pour_ne_pas_redemarrer(self):
        os.environ["X30_REDEMARRER_APRES_SATURE"] = "0"
        self.ajouter({"nom": "g", "depart": 60, "configs": [{"NOM": "s1", "max_essais": 1}]})
        self.issues = [("sature", True)]
        self.b._tourner(False, False)
        self.assertNotIn(("arreter",), self.evts)


class TestPairesAA(_Balayage):
    """(Sol, 19/11) des paires A/A avant l'A/B/B/A : même configuration, même graine, même trafic, ordre équilibré."""

    def setUp(self):
        super().setUp()
        self.b.arreter_service = lambda: self.evts.append(("arreter",))
        self.joues = []
        self.issue = lambda suffixe: ("tenu", 5.0)

        def faux_essai(gnom, c, debit, mode, base, nsys_s=0, suffixe="", graine=None, long=False):
            d = os.path.join(self.b.AT, "essais", f"{c['NOM']}{suffixe}")
            os.makedirs(d, exist_ok=True)
            json.dump(x30.manifeste_trafic(journal_trafic(6, decale=graine or 0), graine, debit, "s"), open(os.path.join(d, "trafic.json"), "w"))
            etat, t95 = self.issue(suffixe)
            self.joues.append((c["NOM"], suffixe, graine))
            self.evts.append(("essai", c["NOM"], suffixe))
            l = {"type": "essai", "id": f"{c['NOM']}-01-{debit}{suffixe}", "config": c["NOM"], "debit": debit, "etat": etat, "dossier": d,
                 "identite": "i-" + c["NOM"], "tour_p95_s": t95, "graine": graine, "t": int(time.time())}
            self.b.ecrire(l)
            return l
        self.b.essai = faux_essai

    def test_ordre_et_effet(self):
        self.assertEqual(x30.ordre_paires_aa(1, 3), [0, 0, 0])
        self.assertEqual(x30.ordre_paires_aa(2, 4), [0, 1, 1, 0])
        # l'A/B/B/A du 19/11 lu comme deux paires : le second passage pire à chaque fois (6,39 → 21,9 s ; 5,79 → 20,2 s)
        p = lambda a, b, tr=True: {"passages": [{"etat": "sature", "tour_p95_s": a}, {"etat": "sature", "tour_p95_s": b}], "trafic": {"identique": tr}}   # noqa: E731
        self.assertEqual(x30.effet_ordre([p(6.39, 21.9), p(5.79, 20.2)])["verdict"], "suspect")
        self.assertEqual(x30.effet_ordre([p(6.0, 6.2), p(5.0, 5.1)])["verdict"], "absent")
        self.assertEqual(x30.effet_ordre([p(6.0, 20.0), p(20.0, 6.0)])["verdict"], "mixte")
        self.assertEqual(x30.effet_ordre([p(6.0, 20.0, tr=False)])["verdict"], "inexploitable")
        t = {"passages": [{"etat": "tenu", "tour_p95_s": 5}, {"etat": "sature", "tour_p95_s": "inf"}], "trafic": {"identique": True}}
        self.assertEqual(x30.effet_ordre([t])["paires"], ["second_pire"])
        self.assertTrue(x30.est_abab({"id": "a-01-615-aa2B1"})); self.assertFalse(x30.est_abab({"id": "a-01-615"}))

    def test_paires_aa_equilibrees_meme_graine_service_neuf(self):
        self.ajouter({"nom": "g", "paires_aa": 2, "configs": [{"NOM": "a"}, {"NOM": "b", "MBT": 8192}]})
        cfgs = {c["NOM"]: c for _, g in self.b.grilles() for c in g["configs"]}
        self.issue = lambda s: ("sature", 20.0) if s.endswith("2") else ("sature", 6.0)
        l = self.b.paires_aa("g", [cfgs["a"], cfgs["b"]], 615, 2, None)
        self.assertEqual([(n, s) for n, s, _ in self.joues], [("a", "-aa1A1"), ("a", "-aa1A2"), ("b", "-aa2B1"), ("b", "-aa2B2")])
        g = [x[2] for x in self.joues]
        self.assertEqual((g[0], g[2]), (g[1], g[3])); self.assertNotEqual(g[0], g[2])          # une graine par paire
        self.assertEqual(self.evts[:3], [("arreter",), ("servir", "a"), ("essai", "a", "-aa1A1")])   # chaque passage : service relancé
        self.assertEqual(sum(1 for e in self.evts if e == ("arreter",)), 4)
        self.assertTrue(all(p["trafic"]["identique"] for p in l["paires"]))
        self.assertEqual(l["effet_ordre"]["verdict"], "suspect")
        self.assertEqual(x30.essais_de(self.b.resultats(), "a", "i-a"), [])                  # jamais comptées dans la recherche
        self.assertIn("paires A/A", x30.texte_resume(x30.resume(self.b.AT, 1.9)))

    def test_un_effet_d_ordre_suspect_rend_la_confirmation_indecise(self):
        os.environ["X30_PAIRES_AA"] = "1"
        self.ajouter({"nom": "g", "configs": [{"NOM": "a"}, {"NOM": "b", "MBT": 8192}]})
        cfgs = {c["NOM"]: c for _, g in self.b.grilles() for c in g["configs"]}
        issues = {"-aa1A1": ("tenu", 5.0), "-aa1A2": ("sature", 20.0), "-ab1A": ("sature", 20.0), "-ab2B": ("tenu", 5.0),
                  "-ab3B": ("tenu", 5.0), "-ab4A": ("tenu", 5.0)}
        self.issue = lambda s: issues[s]
        dec = self.b.confirmer(self.b.grilles()[0][0], cfgs["b"], {"config": "a", "debit": 615}, 615, cfgs)
        self.assertEqual(dec["verdict"], "indecis"); self.assertIn("effet d'ordre", dec["raison"])
        self.assertEqual(dec["paires_aa"]["verdict"], "suspect")
        self.assertEqual([s for _, s, _ in self.joues], ["-aa1A1", "-aa1A2", "-ab1A", "-ab2B", "-ab3B", "-ab4A"])
        # sans paires A/A, le même A/B/B/A est confirmé
        os.environ["X30_PAIRES_AA"] = "0"
        self.assertEqual(self.b.confirmer("g", cfgs["b"], {"config": "a", "debit": 615}, 615, cfgs)["verdict"], "confirme")

    def test_grille_paires_aa_bornee(self):
        with self.assertRaises(x30.ErreurConfig):
            self.ajouter({"nom": "g", "paires_aa": 9, "configs": [{"NOM": "a"}]})


ARCHIVE_FLUX = os.path.join(DEPOT, "charge", "pod", "archive_flux.py")


class TestArchiveFlux(unittest.TestCase):
    """La copie finale en plusieurs flux, reprise par morceau, réservée sur la taille réelle (atelier ×N, 19/11)."""

    def archive(self, n):
        import hashlib
        d = tempfile.mkdtemp()
        f = os.path.join(d, "seance-finale.tar.zst")
        open(f, "wb").write(os.urandom(n))
        return d, f, hashlib.sha256(open(f, "rb").read()).hexdigest()

    def lancer(self, d, n, h, source, *opts):
        dest = os.path.join(d, "mac", "arch")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        r = subprocess.run([sys.executable, ARCHIVE_FLUX, "--dest", dest, "--octets", str(n), "--empreinte", h,
                            "--compteur", os.path.join(d, "trafic.json"), "--progres", os.path.join(d, "progres"), "--pause-s", "0.2", *opts, "--", *source],
                           capture_output=True, text=True, timeout=120)
        return r, (json.loads(r.stdout) if r.stdout.strip() else {}), dest

    def compteur(self, d):
        return json.load(open(os.path.join(d, "trafic.json")))["octets"]

    @staticmethod
    def source(f):
        return ["bash", "-c", f"tail -c +{{debut1}} '{f}' | head -c {{longueur}}"]

    def test_morceaux(self):
        sys.path.insert(0, os.path.join(DEPOT, "charge", "pod"))
        import archive_flux
        m = archive_flux.morceaux(1000, 4, 300)
        self.assertEqual(len(m), 4); self.assertEqual(sum(n for _, n in m), 1000); self.assertEqual(m[0], (0, 250))
        self.assertEqual(len(archive_flux.morceaux(1000, 2, 100)), 10)

    def test_lien_lent_plusieurs_flux_reserve_la_taille_reelle(self):
        n = 1_400_000
        d, f, h = self.archive(n)
        t0 = time.time()
        r, j, dest = self.lancer(d, n, h, self.source(f), "--flux", "4", "--morceau-octets", "200000", "--debit-flux", "250000")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(j["ok"]); self.assertEqual(j["flux"], 4); self.assertEqual(j["morceaux"], 7)
        self.assertLess(time.time() - t0, 0.75 * n / 250000)                                # plus vite qu'un flux seul à 250 Ko/s
        self.assertEqual(open(dest, "rb").read(), open(f, "rb").read())
        self.assertEqual(self.compteur(d), n); self.assertEqual(j["reserve"], n)          # la taille réelle, jamais B × T
        o, a, _ = open(os.path.join(d, "progres")).read().split()
        self.assertEqual((int(o), int(a)), (n, n))
        self.assertFalse(os.path.exists(dest + ".morceaux"))

    def test_au_plus_six_flux(self):
        n = 100_000
        d, f, h = self.archive(n)
        r, j, _ = self.lancer(d, n, h, self.source(f), "--flux", "10")
        self.assertTrue(j["ok"]); self.assertEqual(j["flux"], 6)

    def test_coupures_reprises_a_l_octet_pres_et_reservees_a_leur_tour(self):
        n = 600_000
        d, f, h = self.archive(n)
        marques = os.path.join(d, "marques"); os.makedirs(marques)
        # les deux premiers appels coupés à mi-morceau (une connexion SSH perdue), les suivants entiers
        src = ["bash", "-c", 'k=$(ls "$0" | wc -l); touch "$0/$1"; if [ "$k" -lt 2 ]; then tail -c +$1 "$2" | head -c $(( $3 / 2 )); exit 255; '
               'else tail -c +$1 "$2" | head -c $3; fi', marques, "{debut1}", f, "{longueur}"]
        r, j, dest = self.lancer(d, n, h, src, "--flux", "1", "--morceau-octets", "200000")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(j["ok"]); self.assertEqual(j["reprises"], 2)
        self.assertEqual(open(dest, "rb").read(), open(f, "rb").read())
        m0 = [x for x in j["journal"] if x["morceau"] == 0]
        self.assertEqual([(x["debut"], x["demandes"], x["recus"]) for x in m0],             # repris où il s'était arrêté
                         [(0, 200000, 100000), (100000, 100000, 50000), (150000, 50000, 50000)])
        self.assertEqual(self.compteur(d), n + 100000 + 50000)                              # chaque reprise réservée à son tour

    def test_flux_immobile_coupe_puis_repris(self):
        n = 300_000
        d, f, h = self.archive(n)
        marques = os.path.join(d, "marques"); os.makedirs(marques)
        src = ["bash", "-c", 'k=$(ls "$0" | wc -l); touch "$0/$1"; if [ "$k" -lt 1 ]; then tail -c +$1 "$2" | head -c 1000; sleep 60; '
               'else tail -c +$1 "$2" | head -c $3; fi', marques, "{debut1}", f, "{longueur}"]
        t0 = time.time()
        r, j, dest = self.lancer(d, n, h, src, "--flux", "1", "--morceau-octets", "300000", "--immobile-s", "1.5")
        self.assertTrue(j["ok"], r.stdout + r.stderr); self.assertLess(time.time() - t0, 30)
        self.assertEqual(j["journal"][0]["code"], "immobile"); self.assertEqual(j["journal"][1]["debut"], 1000)

    def test_plafond_rien_ne_part(self):
        n = 200_000
        d, f, h = self.archive(n)
        json.dump({"octets": 9_900_000}, open(os.path.join(d, "trafic.json"), "w"))
        r, j, dest = self.lancer(d, n, h, self.source(f), "--plafond-octets", "10000000")
        self.assertEqual(r.returncode, 3); self.assertIn("plafond du trafic", j["refus"])
        self.assertEqual(self.compteur(d), 9_900_000); self.assertFalse(os.path.exists(dest))

    def test_empreinte_differente_rien_n_est_garde(self):
        n = 100_000
        d, f, _ = self.archive(n)
        r, j, dest = self.lancer(d, n, "0" * 64, self.source(f))
        self.assertEqual(r.returncode, 1); self.assertFalse(j["ok"]); self.assertIn("empreinte différente", j["raison"])
        self.assertFalse(os.path.exists(dest)); self.assertFalse(os.path.exists(dest + ".morceaux"))

    def test_les_chemins_de_copie_l_utilisent(self):
        mac = open(os.path.join(POD, "essai-h100-mac.sh")).read()
        rec = open(os.path.join(POD, "recuperer-cloture.sh")).read()
        for s in (mac, rec):
            self.assertIn("charge/pod/archive_flux.py", s); self.assertIn("tail -c +{debut1}", s); self.assertIn("head -c {longueur}", s)
        self.assertNotIn("archive_bornee.py\" --", rec); self.assertNotIn("copie_archive.py\" --dest", mac)
        self.assertIn('--progres "$DEST.progres-copie"', mac)
        for f in ("essai-h100-mac.sh", "recuperer-cloture.sh", "garde-mac.sh"):          # le bash 3.2 du Mac
            self.assertEqual(subprocess.run(["/bin/bash", "-n", os.path.join(POD, f)]).returncode, 0, f)


class TestGardeCopieLente(unittest.TestCase):
    """La garde du Mac a coupé (code 143) une copie finale lente après 305 s sans battement : les octets reçus comptent."""

    def test_une_copie_qui_avance_tient_la_garde_une_copie_immobile_non(self):
        d = tempfile.mkdtemp(); dest = os.path.join(d, "seance")
        open(dest + ".battement", "w").write(str(int(time.time()) - 600))                  # le suivi bloqué dans la copie
        open(dest + ".args", "w").write("--loueur vast --id 4242 --nom test ")
        suivi = subprocess.Popen(["sleep", "300"])
        self.addCleanup(suivi.kill)
        sortie = os.path.join(d, "relais.txt")
        env = {**os.environ, "GARDE_DELAI_S": "4", "GARDE_PAS_S": "1", "GARDE_COMMANDE": f"echo relais >> {sortie}"}
        o = 0

        def avancer():
            nonlocal o
            o += 255_000
            open(dest + ".progres-copie.tmp", "w").write(f"{o} 333335435 {int(time.time())}\n")
            os.replace(dest + ".progres-copie.tmp", dest + ".progres-copie")
        avancer()
        g = subprocess.Popen(["bash", os.path.join(POD, "garde-mac.sh"), dest, str(suivi.pid)], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        fin = time.time() + 9
        while time.time() < fin:                                                           # 9 s de copie qui avance (garde à 4 s)
            avancer(); time.sleep(1)
        self.assertIsNone(suivi.poll()); self.assertFalse(os.path.exists(sortie))           # jamais relevé tant qu'elle avance
        g.wait(timeout=20)                                                                 # immobile : relevée après le délai
        suivi.wait(timeout=10)
        self.assertIn("relais", open(sortie).read())
        self.assertIn("ne progresse plus", open(dest + ".log").read())


class TestSurMachineFin(unittest.TestCase):
    """sur-machine.sh --lire rendait les 64 premiers Kio ; --fin rend les derniers, sans être une commande de l'atelier."""

    def test_fin_bornee_comptee_et_hors_file(self):
        w = tempfile.mkdtemp()
        os.makedirs(os.path.join(w, "seance", "atelier", "file"))
        log = os.path.join(w, "seance", "seance.log")
        open(log, "w").write("".join(f"ligne {i:06d}\n" for i in range(20000)))           # ≈ 254 Kio
        compteur = os.path.join(w, "trafic.json")
        sm = lambda *a: subprocess.run(["/bin/bash", os.path.join(ATELIER, "sur-machine.sh"), "--a-sec", w, *a],   # noqa: E731
                                       capture_output=True, env={**os.environ, "COMPTEUR": compteur}, timeout=60)
        r = sm("--fin", "seance/seance.log")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(r.stdout), 16384); self.assertTrue(r.stdout.endswith(b"ligne 019999\n"))
        r = sm("--fin", "seance/seance.log", "--kio", "64")
        self.assertEqual(len(r.stdout), 65536)
        self.assertEqual(json.load(open(compteur))["octets"], 16384 + 65536)               # comptées dans le trafic montant
        self.assertEqual(sm("--fin", "seance/seance.log", "--kio", "65").returncode, 2)
        self.assertEqual(sm("--fin", "../etc/passwd").returncode, 2)
        self.assertTrue(sm("--lire", "seance/seance.log").stdout.startswith(b"ligne 000000\n"))   # --lire : le début, inchangé
        self.assertEqual(os.listdir(os.path.join(w, "seance", "atelier", "file")), [])     # jamais une commande : l'inactivité court
