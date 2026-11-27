"""Les règles de la clôture v9 (charge/cloture.py), la collecte (charge/collecte.py) et la découverte des processus."""
import json
import math
import os
import tempfile
import unittest

from charge import cloture as c
from charge import collecte as co
from charge.sondes import role_processus


def journal(chemin, retards, n_prevues=100, n_lancees=None, debit=300.0):
    with open(chemin, "w") as f:
        def w(d):
            f.write(json.dumps(d) + "\n")
        w({"type": "seance", "t": 0.0, "debut_mur": 1000.0, "config": {}})
        w({"type": "palier", "evenement": "chauffe", "t": 0.0, "debit": debit})
        w({"type": "palier", "evenement": "fenetre", "t": 10.0, "debit": debit})
        for k in range(n_prevues):
            t = 10.0 + k * 0.2
            lance = t if n_lancees is None or k < n_lancees else 30.5
            w({"type": "prevue", "numero": k, "prevu": t, "lance": lance})
        for k, r in enumerate(retards):
            t = 10.0 + k * 0.05
            w({"type": "tour", "prevu": t, "envoi": t + r, "retard_envoi": r, "fin": t + 1, "resultat": "ok", "appels": 2})
            w({"type": "appel", "envoi": t + r, "premier": t + r + 0.2, "fin": t + r + 0.5, "statut": "ok", "conv": f"c{k}"})
        w({"type": "palier", "evenement": "fin_fenetre", "t": 30.0, "debit": debit})
        w({"type": "fin", "t": 40.0})


class Instrument(unittest.TestCase):
    def test_retard_p99(self):
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "journal.jsonl")
            journal(j, [0.001] * 300)
            self.assertTrue(c.instrument(j)["ok"])
            journal(j, [0.001] * 290 + [0.4] * 10)          # 3 % des tours à 400 ms : p99 > 50 ms
            i = c.instrument(j)
            self.assertFalse(i["ok"])
            self.assertIn("retard d'injection p99", i["raisons"][0])

    def test_debit_offert_contre_le_calendrier(self):
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "journal.jsonl")
            journal(j, [0.001] * 300, n_prevues=100, n_lancees=97)   # 3 arrivées lancées après la fenêtre
            i = c.instrument(j)
            self.assertFalse(i["ok"])
            self.assertAlmostEqual(i["ecart_offert"], -0.03, places=3)
            journal(j, [0.001] * 300, n_prevues=100, debit=320.0)   # le calendrier seul sous le nominal : pas la faute de l'instrument
            i = c.instrument(j)
            self.assertTrue(i["ok"])
            self.assertLess(i["ecart_calendrier_nominal"], 0)


class Temoin(unittest.TestCase):
    def test_montee_de_la_ligne_droite(self):
        # 328 → 378 → 438 → 500, puis +10 % tant que ça tient, jusqu'au premier échec
        self.assertEqual(c.montee_temoin(328)[:5], [378, 438, 500, 550, 605])
        s = c.suivant_temoin
        self.assertEqual(s([], 328), 328)
        self.assertEqual(s([(328, "valide")], 328), 378)
        self.assertEqual(s([(328, "valide"), (378, "valide")], 328), 438)
        self.assertIsNone(s([(328, "valide"), (378, "valide"), (438, "rejete")], 328))      # le premier échec arrête
        j = [(328, "valide"), (378, "valide"), (438, "valide"), (500, "valide")]
        self.assertEqual(s(j, 328), 550)
        self.assertEqual(s([(328, "rejete")], 328), 312)                                   # une descente, une seule
        self.assertIsNone(s([(328, "rejete"), (312, "rejete")], 328))
        tout = [(328, "valide")] + [(x, "valide") for x in c.montee_temoin(328)]
        self.assertIsNone(s(tout, 328))                                                    # borne : six pas de +10 % au plus

    def test_genou(self):
        self.assertEqual(c.genou_temoin([(328, "valide"), (378, "rejete")], 328), 328)
        self.assertEqual(c.genou_temoin([(328, "valide"), (378, "valide"), (438, "rejete")], 328), 378)
        self.assertEqual(c.genou_temoin([(328, "rejete"), (312, "valide")], 328), 312)
        self.assertIsNone(c.genou_temoin([(328, "rejete"), (312, "rejete")], 328))


class Criblage(unittest.TestCase):
    def test_suivant(self):
        self.assertEqual(c.suivant_criblage([], 300, 345), 345)
        self.assertIsNone(c.suivant_criblage([(345, "rejete")], 300, 345))
        self.assertEqual(c.suivant_criblage([(345, "valide")], 300, 345), 300)
        self.assertIsNone(c.suivant_criblage([(345, "valide"), (300, "valide")], 300, 345))

    def test_signal(self):
        t = {"genou": 300, "seuil": 345, "premier_token_p99_au_genou": 0.60}
        p = lambda e, ttft=0.6, p95=5.0: {"etat": e, "premier_token_p99_s": ttft, "tour_p95_s": p95}  # noqa: E731
        r = c.criblage(t, {"mtp4": {"345": p("valide", p95=5.2), "300": p("valide", 0.65)},
                           "api2": {"345": p("valide", p95=5.0), "300": p("valide", 0.70)},
                           "budget1024": {"345": p("rejete")},
                           "graphes": {"345": p("valide", p95=4.0), "300": p("rejete", 0.50)},
                           "numa": {"345": {**p("valide", p95=3.0), "instrument_ok": False, "instrument_raisons": ["retard"]},
                                    "300": p("valide", 0.5)}})
        self.assertTrue(r["bras"]["mtp4"]["signal"])           # 0,65 ≤ 0,60 × 1,10
        self.assertFalse(r["bras"]["api2"]["signal"])          # 0,70 > 0,66 : premier token dégradé
        self.assertFalse(r["bras"]["budget1024"]["signal"])
        self.assertFalse(r["bras"]["graphes"]["signal"])       # premier token bon, mais palier au genou rejeté
        self.assertFalse(r["bras"]["numa"]["signal"])          # instrument à réparer au seuil
        self.assertEqual(r["gagnant"], "mtp4")


class Candidats(unittest.TestCase):
    def diag(self, limite, **k):
        d = {"haut": {"instrument": {"ok": True}, "processus": {}}, "verdict_haut": {"limite": limite},
             "moe": {"choisi": "TRITON", "possibles": ["FLASHINFER_CUTLASS", "TRITON", "MARLIN"]}, "mtp_par_position": {"2": 0.55}}
        d.update(k)
        return d

    def test_regles(self):
        b = lambda d: [x["bras"] for x in c.choisir_candidats(d)]  # noqa: E731
        os.environ.pop("CANDIDATS", None)
        self.assertEqual(b(self.diag("frontal d'API")), ["api2", "budget1024"])
        self.assertEqual(b(self.diag("carte")), ["moe:flashinfer_cutlass", "mtp4"])
        self.assertEqual(b(self.diag("Python du cœur moteur", mtp_par_position={"2": 0.3})), ["mtp2", "graphes"])
        self.assertEqual(b(self.diag(c.FIL_MOTEUR)), ["mtp4", "graphes"])
        # un bridage du quota CPU n'appelle pas NUMA (une affinité n'y change rien) ; des moteurs hors nœud, oui
        d = self.diag("aucun processus saturé")
        d["haut"]["processus"] = {"cgroup": {"bridages": 40}}
        self.assertNotIn("numa", b(d))
        self.assertEqual(b(self.diag("aucun processus saturé", numa={"hors_noeud": True}))[0], "numa")
        self.assertEqual(b(self.diag("aucun processus saturé")), ["budget1024", "mtp4"])
        self.assertEqual(b(self.diag("carte", graphes={"part_remplissage": 0.2, "part_pas_sans_graphe": 0.0}))[0], "graphes")
        self.assertEqual(b({"haut": {"instrument": {"ok": False}}}), [])     # instrument à réparer : aucun
        os.environ["CANDIDATS"] = "mtp4,api2,numa"
        try:
            self.assertEqual(b({}), ["mtp4", "api2"])
        finally:
            os.environ.pop("CANDIDATS")

    def test_args(self):
        self.assertEqual(c.args_bras("mtp4"), {"spec": 4})
        self.assertEqual(c.args_bras("moe:triton"), {"args": ["--moe-backend", "triton"]})
        tailles = [int(x) for x in c.args_bras("graphes")["args"][1:]]
        self.assertTrue(all(x % 4 == 0 for x in tailles) and max(tailles) == 256)
        with self.assertRaises(ValueError):
            c.args_bras("inconnu")


class QuiLimite(unittest.TestCase):
    def d(self, procs, smi=None):
        return {"instrument": {"ok": True, "raisons": []}, "processus": {"processus": procs},
                "carte": {"smi": {"occupation_moyenne_pc": smi}} if smi is not None else {}}

    def test_ordre(self):
        m = {"role": "moteur", "part_fil_sature": 0.8}
        # sans échantillon py-spy, un fil à 100 % ne prouve pas que Python limite (relecture de Sol)
        self.assertEqual(c.qui_limite(self.d({"moteur_1": m}, smi=70))["limite"], c.FIL_MOTEUR)
        d = self.d({"moteur_1": m}, smi=70)
        d["pyspy"] = {"moteur_1": {"echantillons": 100, "natif": 10, "fil_max": 0.95, "part_attente_native": 0.1}}
        self.assertEqual(c.qui_limite(d)["limite"], c.PYTHON_CONFIRME)
        d["pyspy"]["moteur_1"]["part_attente_native"] = 0.6        # surtout une attente de la carte : pas Python
        v = c.qui_limite(d)
        self.assertEqual(v["limite"], c.FIL_MOTEUR)
        self.assertIn("attente native", v["signaux"][0])
        self.assertEqual(c.qui_limite(self.d({"moteur_1": m}, smi=99))["limite"], "carte")
        self.assertEqual(c.qui_limite(self.d({"moteur_1": m}), {"part_occupee": 0.95})["limite"], "carte")
        self.assertEqual(c.qui_limite(self.d({"api_1": {"role": "api", "part_fil_sature": 0.6}}, smi=60))["limite"], "frontal d'API")
        self.assertEqual(c.qui_limite(self.d({"routeur": {"role": "routeur", "part_fil_sature": 0.7}}, smi=60))["limite"], "routeur")
        self.assertEqual(c.qui_limite(self.d({"moteur_1": {"role": "moteur", "part_fil_sature": 0.1}}, smi=60))["limite"], "aucun processus saturé")
        self.assertEqual(c.qui_limite({"instrument": {"ok": False, "raisons": ["x"]}})["limite"], "instrument")


class Cout(unittest.TestCase):
    def test_alleger(self):
        sans = {"temps_par_token_s": 0.0100, "tour_p50_s": 1.70, "premier_token_p50_s": 0.029}
        self.assertFalse(c.cout_instrumentation(sans, {**sans, "premier_token_p50_s": 0.031})["alleger"])   # la file seule
        self.assertTrue(c.cout_instrumentation(sans, {**sans, "temps_par_token_s": 0.0103})["alleger"])
        self.assertTrue(c.cout_instrumentation(sans, {**sans, "tour_p50_s": 1.80})["alleger"])


class Paires(unittest.TestCase):
    def test_grille(self):
        g = c.grille_comparaison(300)
        self.assertEqual(g, [300, 323, 347, 373, 401])
        s = c.suivant_grille
        self.assertEqual(s(g, []), 347)
        self.assertEqual(s(g, [(347, "valide")]), 373)
        self.assertIsNone(s(g, [(347, "valide"), (373, "rejete")]))
        self.assertEqual(s(g, [(347, "rejete")]), 323)
        self.assertIsNone(s(g, [(347, "rejete"), (323, "valide")]))
        self.assertEqual(c.capacite_grille(g, [(347, "rejete"), (323, "valide")])["accepte"], 323)

    def test_ordre(self):
        o = c.ordre_paires(6, 7301117)
        self.assertEqual(sorted(o), ["AB"] * 3 + ["BA"] * 3)
        self.assertEqual(o, c.ordre_paires(6, 7301117))

    def test_intervalle(self):
        r = c.paires([(300, 360), (300, 373), (300, 347), (300, 330), (300, 360), (300, 345)])
        self.assertGreater(r["gain_estime"], 0.15)
        self.assertGreater(r["intervalle_95"][0], 0)
        self.assertLess(r["intervalle_95"][0], 0.15)
        self.assertIn("crédible", r["conclusion"])
        self.assertIn("établi", c.paires([(300, 360)] * 3 + [(300, 361)] * 3)["conclusion"])
        self.assertIn("exploratoire", c.paires([(300, 360), (300, 347)])["conclusion"])
        # une capacité seulement bornée par la grille (« au moins ») : exploratoire, et l'encadrement publié
        enc = [({"forme": "encadrée"}, {"forme": "encadrée"})] * 5 + [({"forme": "encadrée"}, {"forme": "au moins"})]
        r2 = c.paires([(300, 360), (300, 373), (300, 347), (300, 330), (300, 360), (300, 345)], enc)
        self.assertEqual(r2["paires_bornees_par_la_grille"], [6])
        self.assertIn("bornées par la grille", r2["conclusion"])
        self.assertEqual(c.paires([(300, 300)] * 4)["conclusion"], "pas de gain crédible")


class DerniersEssais(unittest.TestCase):
    def test_le_rejeu_pour_l_instrument_remplace(self):
        with tempfile.TemporaryDirectory() as d:
            g = os.path.join(d, "grille.txt")
            open(g, "w").write("345 p345 instrument\n345 p345-r1 valide\n328 p328 valide\n")
            self.assertEqual(c.dernier_essai(g), {345: "p345-r1", 328: "p328"})
            open(g, "w").write("328 sans-profil-328 valide\n328 haut-328 rejete\n345 seuil-345 instrument\n345 seuil-345-r1 valide\n")
            self.assertEqual(c.dernier_nomme(g, "seuil-345"), "seuil-345-r1")
            self.assertEqual(c.dernier_nomme(g, "sans-profil-", prefixe=True), "sans-profil-328")   # même débit que haut-328
            self.assertIsNone(c.dernier_nomme(g, "retenu-328"))


class InstrumentMulti(unittest.TestCase):
    def test_arrivees_recues_et_palier_invalide(self):
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "journal.jsonl")
            journal(j, [0.001] * 300, n_prevues=100)
            with open(j, "a") as f:
                for k in range(95):   # 95 arrivées reçues par les travailleurs sur 100 prévues
                    f.write(json.dumps({"type": "recue", "numero": k, "t": 10.0 + k * 0.2 + 0.002}) + "\n")
            i = c.instrument(j)
            self.assertFalse(i["ok"])
            self.assertEqual(i["reconciliation"]["recues"], 95)
            self.assertIn("reçues par les travailleurs", i["raisons"][0])
            journal(j, [0.001] * 300, n_prevues=100)
            with open(j, "a") as f:
                f.write(json.dumps({"type": "palier", "evenement": "invalide", "t": 20.0, "raison": "travailleur 2 mort"}) + "\n")
            i = c.instrument(j)
            self.assertFalse(i["ok"])
            self.assertIn("travailleur 2 mort", i["raisons"][0])


def base_nsys(chemin, debut_utc, capture, noyaux, sans_horloge=False):
    import sqlite3
    if os.path.exists(chemin):
        os.remove(chemin)
    db = sqlite3.connect(chemin)
    if not sans_horloge:
        db.execute("CREATE TABLE TARGET_INFO_SESSION_START_TIME (utcEpochNs INTEGER, utcTime TEXT, localTime TEXT)")
        db.execute("INSERT INTO TARGET_INFO_SESSION_START_TIME VALUES (?, '', '')", (debut_utc,))
    db.execute("CREATE TABLE ANALYSIS_DETAILS (globalVid INTEGER, duration INTEGER, startTime INTEGER, stopTime INTEGER)")
    db.execute("INSERT INTO ANALYSIS_DETAILS VALUES (0, 0, ?, ?)", capture)
    db.execute("CREATE TABLE CUPTI_ACTIVITY_KIND_KERNEL (start INTEGER, end INTEGER)")
    db.executemany("INSERT INTO CUPTI_ACTIVITY_KIND_KERNEL VALUES (?, ?)", noyaux)
    db.commit()
    db.close()


class NsysCommun(unittest.TestCase):
    """Les vraies bornes de capture et l'horloge commune (relecture de Sol) : alternance contre recouvrement."""

    def test_alternance_et_recouvrement(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.sqlite"), os.path.join(d, "b.sqlite")
            # moteur 1 : [0, 1) ms, [2, 3)… ; moteur 2 : [1, 2), [3, 4)… en heure commune ; sa session commence 5 ms plus
            # tard, ses instants relatifs sont donc 5 ms plus petits ; capture de 10 ms chacune, la même en heure commune
            base_nsys(a, 1_000_000_000, (0, 10_000_000), [(k * 2_000_000, k * 2_000_000 + 1_000_000) for k in range(5)])
            base_nsys(b, 1_005_000_000, (-5_000_000, 5_000_000), [(k * 2_000_000 + 1_000_000 - 5_000_000, k * 2_000_000 + 2_000_000 - 5_000_000) for k in range(5)])
            r = c.nsys_sqlite([a, b])
            self.assertTrue(r["horloge_commune"])
            self.assertAlmostEqual(r["part_occupee"], 1.0)
            self.assertAlmostEqual(r["part_recouvrement"], 0.0)
            self.assertAlmostEqual(r["part_un_seul_moteur"], 1.0)
            self.assertEqual(r["part_occupee_par_moteur"], [0.5, 0.5])
            # le silence au début de la capture compte (la fenêtre commence à la capture, pas au premier noyau)
            base_nsys(a, 1_000_000_000, (0, 20_000_000), [(10_000_000 + k * 2_000_000, 10_000_000 + k * 2_000_000 + 2_000_000) for k in range(5)])
            base_nsys(b, 1_000_000_000, (0, 20_000_000), [(10_000_000 + k * 2_000_000, 10_000_000 + k * 2_000_000 + 2_000_000) for k in range(5)])
            r = c.nsys_sqlite([a, b])
            self.assertAlmostEqual(r["part_occupee"], 0.5)
            self.assertAlmostEqual(r["part_recouvrement"], 0.5)                # les deux ensemble : ce que permet MPS

    def test_exploitable_seulement_complet(self):
        # relecture de Sol (P0-5) : deux traces, des noyaux dans chacune, des bornes valides, une intersection positive
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.sqlite"), os.path.join(d, "b.sqlite")
            base_nsys(a, 1_000_000_000, (0, 10_000_000), [(0, 1_000_000)])
            base_nsys(b, 1_000_000_000, (0, 10_000_000), [(2_000_000, 3_000_000)])
            r = c.nsys_sqlite([a, b])
            self.assertTrue(r["exploitable"], r)
            r = c.nsys_sqlite([a])                                              # une seule instance
            self.assertFalse(r["exploitable"])
            self.assertIn("1 trace(s) sur 2", r["raisons"])
            base_nsys(b, 1_000_000_000, (0, 10_000_000), [])                    # une trace sans noyaux
            r = c.nsys_sqlite([a, b])
            self.assertFalse(r["exploitable"])
            self.assertTrue(any("aucun noyau" in x for x in r["raisons"]))
            base_nsys(b, 2_000_000_000, (0, 10_000_000), [(0, 1)])              # des captures disjointes dans le temps
            r = c.nsys_sqlite([a, b])
            self.assertFalse(r["exploitable"])
            self.assertIn("les captures ne se recouvrent pas dans le temps", r["raisons"])
            base_nsys(b, 1_000_000_000, (5, 5), [(0, 1)])                       # des bornes invalides
            self.assertFalse(c.nsys_sqlite([a, b])["exploitable"])

    def test_sans_horloge_commune(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.sqlite"), os.path.join(d, "b.sqlite")
            base_nsys(a, 0, (0, 10), [(0, 5)], sans_horloge=True)
            base_nsys(b, 0, (0, 10), [(0, 5)], sans_horloge=True)
            r = c.nsys_sqlite([a, b])
            self.assertFalse(r["horloge_commune"])
            self.assertIsNone(r["part_occupee"])                               # rien n'est recoupé entre moteurs
            self.assertFalse(r["exploitable"])
            self.assertTrue(r["notes"])

    def test_signal_d_alternance(self):
        d = {"instrument": {"ok": True, "raisons": []}, "processus": {"processus": {}}, "carte": {}}
        v = c.qui_limite(d, {"part_occupee": 0.95, "part_recouvrement": 0.01, "part_occupee_par_moteur": [0.5, 0.45], "traces": 2})
        self.assertTrue(any("alternent" in x for x in v["signaux"]))


class Natif(unittest.TestCase):
    def test_python_ou_natif(self):
        e = {"echantillons": 100, "natif": 5, "fil_max": 0.95, "part_attente_native": 0.05, "part_feuille_native": 0.7}
        self.assertFalse(c.python_confirme({"moteur_1": e}, "moteur_1"))     # py-spy --native : surtout du code natif
        e["part_feuille_native"] = 0.2
        self.assertTrue(c.python_confirme({"moteur_1": e}, "moteur_1"))
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "x.raw")
            open(f, "w").write("thread (0x1);a (m.py:1);cudaStreamSynchronize (libcudart.so.12) 30\nthread (0x1);a (m.py:1);b (m.py:2) 10\n")
            self.assertEqual(co.resume_raw(f, taux=10, duree=5)["feuille_native"], 30)


class Mps(unittest.TestCase):
    def test_comparaison(self):
        with tempfile.TemporaryDirectory() as d:
            for n, lignes in (("diagnostic", "328 sans-profil-328 valide\n378 seuil-378 valide\n438 seuil-438 rejete\n"),
                              ("mps", "328 mps-328 valide\n378 mps-378 valide\n438 mps-438 valide\n500 mps-500 rejete\n")):
                os.makedirs(os.path.join(d, n))
                open(os.path.join(d, n, "temoin-grille.txt"), "w").write(lignes)
            os.makedirs(os.path.join(d, "mps", "nsys-mps-328"))
            json.dump({"part_occupee": 0.9, "part_recouvrement": 0.6, "horloge_commune": True, "exploitable": True}, open(os.path.join(d, "mps", "nsys-mps-328", "trous.json"), "w"))
            # sans MPS : la première capture n'est pas exploitable (elle est écartée), la seconde, au même débit, l'est
            for n_, t_ in (("nsys-285", {"exploitable": False, "part_recouvrement": 0.9}), ("nsys-328", {"exploitable": True, "part_recouvrement": 0.01})):
                os.makedirs(os.path.join(d, "diagnostic", n_))
                json.dump(t_, open(os.path.join(d, "diagnostic", n_, "trous.json"), "w"))
            json.dump({"etat": "joue"}, open(os.path.join(d, "mps", "etat.json"), "w"))
            m = c.mps_seance(d)
            self.assertEqual((m["sans_mps"]["genou"], m["mps"]["genou"]), (378, 438))
            self.assertEqual((m["sans_mps"]["nature"], m["mps"]["nature"]), ("borné", "borné"))
            self.assertAlmostEqual(m["gain_au_genou"], 438 / 378 - 1, places=3)
            self.assertEqual(m["mps"]["nsys"]["part_recouvrement"], 0.6)
            self.assertEqual((m["sans_mps"]["nsys"]["capture"], m["nsys_au_meme_debit"]), ("nsys-328", True))
            self.assertEqual([x["debit"] for x in m["a_debit_identique"]], [328, 378, 438])
            self.assertEqual(m["etat"], "joue")
            # une montée MPS interrompue (faute de temps) : une borne basse, pas de gain chiffré
            open(os.path.join(d, "mps", "temoin-grille.txt"), "w").write("328 mps-328 valide\n378 mps-378 valide\n")
            m = c.mps_seance(d)
            self.assertEqual(m["mps"]["nature"], "borne basse")
            self.assertIsNone(m["gain_au_genou"])
            self.assertEqual(m["bornes_du_gain"]["mps"], [378, None])


class Profils(unittest.TestCase):
    def test_trous(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "t.csv")
            with open(f, "w") as x:
                x.write("Start (ns),Duration (ns),CorrId,Name\n")
                t = 0
                for k in range(100):
                    x.write(f"{t},500,{k},k\n"); t += 1000          # 50 % occupée, trous de 500 ns
                x.write(f"{t + 200000},500,0,\"[CUDA memcpy Host-to-Device]\"\n")   # une copie : ignorée
            r = c.nsys_trous(f)
            self.assertAlmostEqual(r["part_occupee"], 0.5, places=2)
            self.assertEqual(r["trous_sup_100us"], 0)

    def test_trous_deux_moteurs_fenetre_explicite(self):
        # moteur 1 occupé sur [0, 50 µs), moteur 2 sur [50, 100 µs) : la carte est pleine sur 100 µs ; sur une fenêtre
        # capturée de 200 µs, le silence du bord compte : occupée à 50 %
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.csv"), os.path.join(d, "b.csv")
            open(a, "w").write("Start (ns),Duration (ns),Name\n0,50000,k\n")
            open(b, "w").write("Start (ns),Duration (ns),Name\n50000,50000,k\n")
            r = c.nsys_trous([a, b])
            self.assertAlmostEqual(r["part_occupee"], 1.0)
            self.assertEqual(r["part_occupee_par_moteur"], [0.5, 0.5])
            r = c.nsys_trous([a, b], fenetre_s=200e-6)
            self.assertAlmostEqual(r["part_occupee"], 0.5)
            self.assertEqual(r["traces"], 2)
            # un noyau long commencé tôt finit après un court commencé plus tard : la fin maximale compte
            open(a, "w").write("Start (ns),Duration (ns),Name\n0,100000,long\n10000,1000,court\n")
            self.assertAlmostEqual(c.nsys_trous([a])["part_occupee"], 1.0)

    def test_graphes_mfu(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "vllm.log")
            open(f, "w").write("INFO x] Using TRITON Fp8 MoE backend out of potential backends: ['FLASHINFER_CUTLASS', 'TRITON'].\n"
                               "| Unpadded Tokens | Padded Tokens | Num Paddings | Runtime Mode | Count |\n|---|---|---|---|---|\n"
                               "| 30 | 32 | 2 | FULL | 70 |\n| 4100 | 4100 | 0 | NONE | 30 |\n"
                               "INFO Engine 000: MFU: 75.3 TF/s/device 1210.4 GB/s/device\n")
            g = c.graphes_et_mfu(f)
            self.assertEqual(g["graphes"]["pas"], 100)
            self.assertAlmostEqual(g["graphes"]["part_pas_sans_graphe"], 0.3)
            self.assertEqual(g["mfu"]["tflops_moyen"], 75.3)
            self.assertEqual(g["moe"]["choisi"], "TRITON")

    def test_pyspy(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "x.raw")
            open(f, "w").write("thread (0x1);a (m.py:1);b (m.py:2) 30\nthread (0x1);a (m.py:1);c (m.py:3) 10\nthread (0x2);d (n.py:1) 5\n")
            r = co.resume_raw(f, taux=10, duree=5)
            self.assertEqual(r["propre"][0][0], "b (m.py:2)")
            self.assertAlmostEqual(r["fils"]["thread (0x1)"], 0.8)
            co.flammes_svg(f, os.path.join(d, "x.svg"), "essai")
            self.assertIn("<svg", open(os.path.join(d, "x.svg")).read())

    def test_histos(self):
        t = ('vllm:request_queue_time_seconds_bucket{engine="0",le="0.1"} 3\nvllm:request_queue_time_seconds_bucket{engine="0",le="+Inf"} 5\n'
             'vllm:request_queue_time_seconds_sum{engine="0"} 0.7\nvllm:request_queue_time_seconds_count{engine="0"} 5\n'
             'vllm:num_requests_running{engine="0"} 12\n')
        h, b = co.lire_histos(t)
        self.assertEqual(h["file"], [0.7, 5.0, [3.0, 5.0]])
        self.assertEqual(b["file"], [0.1, "inf"])
        g = co.lire_jauges(t)
        self.assertEqual(g, {"en_cours": 12.0})     # une métrique absente n'apparaît pas (jamais zéro)

    def test_metrics_brut(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "metrics-brut-i1.prom.gz")
            co.ecrire_brut(f, 100.0, 1, 'vllm:num_requests_running{engine="0"} 3\nvllm:x_bucket{le="0.1"} 2\n')
            co.ecrire_brut(f, 105.0, 1, 'vllm:num_requests_running{engine="0"} 4\n')
            r = list(co.lire_brut(f))
            self.assertEqual([x[0] for x in r], [100.0, 105.0])
            self.assertIn('le="0.1"', r[0][2])            # tous les seaux, tels quels

    def test_fils_du_routeur(self):
        # le routeur (et le générateur) ont leurs fils relevés : la règle « routeur » de qui_limite devient accessible
        from charge.sondes import ArbreProcessus
        a = ArbreProcessus({"routeur": os.getpid()}, fils=True, refaire_s=0)
        a.releve()
        x = 0
        for k in range(300000):
            x += k * k
        d = a.releve()[0]
        self.assertEqual(d["role"], "routeur")
        self.assertIn("cpu_fil_max_s", d)
        self.assertGreater(d["fils"], 0)

    def test_roles(self):
        self.assertEqual(role_processus("VLLM::EngineCore"), "moteur")
        self.assertEqual(role_processus("VLLM::APIServer_1 python"), "api")
        self.assertEqual(role_processus("/w/venv/bin/python /w/venv/bin/vllm serve /m --port 8001"), "serve")
        self.assertEqual(role_processus("tee /w/vllm.log"), "autre")


if __name__ == "__main__":
    unittest.main()
