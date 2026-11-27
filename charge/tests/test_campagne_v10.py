"""Tests des règles de la campagne v10 (charge/campagne_v10.py) et de ses scripts (pod/atelier/campagne-v10.sh,
pod/campagne-v10-mac.sh) : aucune machine, aucun réseau, aucune API.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_campagne_v10
"""
import json
import os
import subprocess
import tempfile
import unittest

import yaml

from charge import campagne_v10 as v10
from charge import campagne_v9 as v9
from charge import x30
from outils import audit_semantique_lfm2 as au

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRILLES = os.path.join(RACINE, "pod", "atelier", "grilles")
SHA = "a" * 64


def config_de_grille(fichier, nom):
    with open(os.path.join(GRILLES, fichier)) as f:
        g = yaml.safe_load(f)
    c = next(x for x in g["configs"] if x["NOM"] == nom)
    return {k: v for k, v in c.items() if k in x30.CLES}


def bonnes(**k):
    v = {"V10_GAGNANT": "26b", "P_V10": "615", "FORME_V10": "2", "ECART_BAS_V10": "0.15", "ECART_HAUT_V10": "sans",
         "JEU_FINAL_V10": "test", "ADAPTATEUR_V10_SHA256": SHA, "SUFFIX_K_V10": "0", "PREFIXE_V10": "5568",
         "OCCASIONS_V10": "60"}
    v.update(k)
    return v


class Configurations(unittest.TestCase):
    def test_26b_est_la_configuration_mesuree_epinglee(self):
        # même empreinte de l'atelier que « pe-epingle » (le nom est hors empreinte) : la v10 sert ce qui a été mesuré
        c = v10.config_finale("26b")
        m = config_de_grille("plafond-epinglage.yaml", "pe-epingle")
        self.assertEqual(x30.empreinte(c), x30.empreinte(m))
        self.assertIn("AGENT_EPINGLER_PREFIXE=6112", c["ENV_EN_PLUS"])
        self.assertIn("VLLM_USE_V2_MODEL_RUNNER=0", c["ENV_EN_PLUS"])
        self.assertEqual((c["MPS"], c["N_INSTANCES"], c["MTP_K"]), (1, 2, 3))

    def test_lfm2_est_la_vitesse_mesuree_plus_l_analyseur(self):
        c = v10.config_finale("lfm2")
        m = config_de_grille("sft-lfm2-vitesse.yaml", "s5-lfm2-sft-x3")
        diff = {k for k in set(c) | set(m) if k != "NOM" and c.get(k) != m.get(k)}
        self.assertEqual(diff, {"ARGS_EN_PLUS"})       # seulement l'analyseur d'appels (robots en direct)
        a = x30.args_instance(c)
        self.assertIn("--enable-auto-tool-choice", a)
        self.assertIn("lfm2", a)
        self.assertNotIn("--speculative-config", a)

    def test_suffix(self):
        c = v10.config_finale("lfm2", 4)
        self.assertEqual(c["SUFFIX_K"], 4)
        self.assertTrue(c["NOM"].endswith("-suffix4"))
        self.assertIn('{"method":"suffix","num_speculative_tokens":4}', x30.args_instance(c))
        m = config_de_grille("sft-lfm2-vitesse.yaml", "s5-lfm2-sft-x3-suffix4")
        diff = {k for k in set(c) | set(m) if k != "NOM" and c.get(k) != m.get(k)}
        self.assertEqual(diff, {"ARGS_EN_PLUS"})
        with self.assertRaises(v10.ErreurV10):
            v10.config_finale("26b", 4)
        with self.assertRaises(v10.ErreurV10):
            v10.config_finale("mistral")

    def test_ecrire_config_relue(self):
        with tempfile.TemporaryDirectory() as d:
            r = v10.ecrire_config("lfm2", 0, os.path.join(d, "c.env"))
            self.assertEqual(r["empreinte"], x30.empreinte(x30.lire_config(os.path.join(d, "c.env"))))

    def test_defauts_de_l_atelier_inchanges(self):
        self.assertEqual(x30.DEFAUTS["SUFFIX_K"], 0)
        self.assertEqual(x30.DEFAUTS["N_INSTANCES"], 2)
        self.assertEqual(x30.DEFAUTS["MPS"], 0)


class Formes(unittest.TestCase):
    def test_paliers(self):
        self.assertEqual(v10.paliers(615, 2, 0.15), [523, 615])
        self.assertEqual(v10.paliers(615, 3, 0.15), [523, 615])
        self.assertEqual(v10.paliers(615, 1, 0.15, 0.15), [523, 615, 707])
        self.assertEqual(v10.paliers(1000, 2, 0.10), [900, 1000])
        for args in ((615, 4, 0.15), (615, 2, 0.5), (615, 2, 0.15, 0.15), (615, 1, 0.15), (0, 2, 0.15), (615.0, 2, 0.15)):
            with self.assertRaises(v10.ErreurV10, msg=str(args)):
                v10.paliers(*args)

    def test_forme_par_defaut(self):
        self.assertEqual(v10.FORME_DEFAUT, 2)
        self.assertEqual(v10.FORMES[2]["machines"], 2)
        self.assertEqual(v10.FORMES[3]["machines"], 1)


class Valeurs(unittest.TestCase):
    def test_bonnes_valeurs(self):
        r = v10.verifier(bonnes())
        self.assertEqual(r["paliers"], [523, 615])
        self.assertEqual((r["gagnant"], r["machines"], r["suffix_k"], r["prefixe"], r["occasions"]), ("26b", 2, 0, 5568, 60))
        self.assertEqual(r["conversations_ciblees_par_machine"], 45)
        r = v10.verifier(bonnes(V10_GAGNANT="lfm2", P_V10="1000", SUFFIX_K_V10="4", PREFIXE_V10="6521", FORME_V10="1",
                                ECART_HAUT_V10="0.15"))
        self.assertEqual(r["paliers"], [850, 1000, 1150])
        r = v10.verifier(bonnes(FORME_V10="3"))
        self.assertEqual((r["machines"], r["conversations_ciblees_par_machine"]), (1, 90))

    def test_a_remplir_refuse_avec_toutes_les_raisons(self):
        with self.assertRaises(v10.ErreurV10) as e:
            v10.verifier({k: "A_REMPLIR" for k in v10.CLES_PROTOCOLE})
        for k in v10.CLES_PROTOCOLE:
            self.assertIn(k, str(e.exception))

    def test_contradictions(self):
        for k in (dict(SUFFIX_K_V10="4"), dict(PREFIXE_V10="6000"), dict(V10_GAGNANT="lfm2", SUFFIX_K_V10="7", PREFIXE_V10="1"),
                  dict(ADAPTATEUR_V10_SHA256="xyz"), dict(V10_GAGNANT="31b"), dict(FORME_V10="1"),
                  dict(ECART_HAUT_V10="0.1"), dict(JEU_FINAL_V10="nouveau"), dict(OCCASIONS_V10="4"), dict(P_V10="615.5")):
            with self.assertRaises(v10.ErreurV10, msg=str(k)):
                v10.verifier(bonnes(**k))

    def test_lecture_du_protocole(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p.md")
            with open(p, "w") as f:
                f.write("x `V10_GAGNANT = lfm2` ; `P_V10 = A_REMPLIR` ;\n`SUFFIX_K_V10 = 4`\n")
            v = v10.valeurs(p)
            self.assertEqual((v["V10_GAGNANT"], v["P_V10"], v["PREFIXE_V10"]), ("lfm2", "A_REMPLIR", ""))

    def test_brouillon_rempli_au_gel(self):
        # (gel du 23/11) le brouillon a ses dix valeurs remplies, celles du bloc v10 de banc/PROTOCOLE.md (test_gel_v10)
        p = os.path.join(RACINE, "banc", "protocole-v10-brouillon.md")
        v = v10.valeurs(p)
        self.assertTrue(all(v[k] for k in v10.CLES_PROTOCOLE), "chaque valeur du gel est écrite dans le brouillon")
        self.assertEqual(v10.verifier(v)["forme"], 3)


class Instrument(unittest.TestCase):
    def test_travailleurs(self):
        self.assertEqual(v10.travailleurs(328), 4)
        self.assertEqual(v10.travailleurs(707), 4)
        self.assertEqual(v10.travailleurs(1150), 6)
        self.assertEqual(v10.travailleurs(5000), 8)
        with self.assertRaises(v10.ErreurV10):
            v10.travailleurs(0)

    def test_capacite(self):
        self.assertEqual(v10.paliers_capacite(707), v9.paliers_capacite(707))
        cap = lambda t: {"paliers": [{"debit_demande_s": t, "envoyes": 100, "reussis": 100}]}   # noqa: E731
        # 615/min demande 615/60 × 4,66 × 1,3 = 62,1 appels/s
        self.assertTrue(v10.plafond_instrument(cap(62.2), "523,615")["tout_jouable"])
        p = v10.plafond_instrument(cap(55.0), "523,615")
        self.assertEqual((p["plafond"], p["tout_jouable"], p["un_palier_jouable"]), (523, False, True))
        self.assertFalse(v10.plafond_instrument(cap(33.12), "523,615")["un_palier_jouable"])   # la capacité tenue en v9
        self.assertFalse(v10.plafond_instrument(cap(62.2), "523,615", multiplicateur=2)["tout_jouable"])

    def test_admissible(self):
        e = v10.estimation_palier(600)
        self.assertAlmostEqual(e, round(600 * 55.1 * 0.000417 * 1.1, 3))   # un palier long, plus 10 %
        self.assertTrue(v10.admissible(600, e + 0.01)["admis"])
        self.assertFalse(v10.admissible(600, e - 0.01)["admis"])


class Chiffre(unittest.TestCase):
    def ecrire(self, d, lignes, instrument=None):
        with open(os.path.join(d, "grille.txt"), "w") as f:
            f.write("\n".join(lignes) + ("\n" if lignes else ""))
        if instrument:
            with open(os.path.join(d, "plafond-instrument.txt"), "w") as f:
                f.write(instrument)

    def test_borne_basse(self):
        with tempfile.TemporaryDirectory() as d:
            self.ecrire(d, ["523 p523 valide", "615 p615 instrument", "615 p615-2 valide"])
            self.assertEqual(v10.borne_basse(d), {"debit": 615, "dossier": "p615-2"})
            self.ecrire(d, ["523 p523 rejete", "615 p615 valide"])   # rien au-delà du dernier palier qui passe tout
            self.assertEqual(v10.borne_basse(d)["debit"], None)
            self.assertEqual(v10.borne_basse(os.path.join(d, "absent")), {"debit": None, "dossier": None})

    def test_limite_machine(self):
        with tempfile.TemporaryDirectory() as d:
            self.ecrire(d, ["523 p523 valide", "615 p615 valide"])
            r = v10.limite_machine(d, "523,615")
            self.assertEqual((r["limite_h"], r["forme"], r["encadrement_h"]), (36900, "au moins", None))
            self.ecrire(d, ["523 p523 valide", "615 p615 rejete"])
            r = v10.limite_machine(d, "523,615")
            self.assertEqual((r["limite_h"], r["forme"]), (31380, "au moins"))
            self.ecrire(d, ["523 p523 valide", "615 p615 valide", "707 p707 rejete"])
            self.assertEqual(v10.limite_machine(d, "523,615,707", forme=1)["encadrement_h"], [36900, 42420])
            self.assertIsNone(v10.limite_machine(d, "523,615,707", forme=2)["encadrement_h"])   # forme 1 seulement
            self.ecrire(d, ["523 p523 valide", "615 p615 valide", "707 p707 instrument"])
            self.assertIsNone(v10.limite_machine(d, "523,615,707", forme=1)["encadrement_h"])   # l'instrument ne borne rien
            self.ecrire(d, ["523 p523 valide"], instrument="615 523")
            r = v10.limite_machine(d, "523,615")
            self.assertEqual(r["forme"], "au moins, limitée par l'instrument")
            self.ecrire(d, ["523 p523 rejete"])
            self.assertIsNone(v10.limite_machine(d, "523,615")["limite_h"])
            self.ecrire(d, [])
            os.remove(os.path.join(d, "plafond-instrument.txt"))   # sans plafond d'instrument : rien n'a été joué
            self.assertEqual(v10.limite_machine(d, "523,615")["forme"], "aucun palier joué")


class Occasions(unittest.TestCase):
    def test_borne_unilaterale(self):
        self.assertAlmostEqual(v10.borne_unilaterale(4), 0.5271, places=3)       # 4 occasions : jusqu'à 53 %
        self.assertAlmostEqual(v10.borne_unilaterale(30), 0.0950, places=3)
        self.assertAlmostEqual(v10.borne_unilaterale(60), 0.0487, places=3)
        self.assertLess(abs(v10.borne_unilaterale(30, 1) - 0.1487), 0.002)       # Clopper-Pearson, 1 faute sur 30
        self.assertIsNone(v10.borne_unilaterale(0))
        self.assertEqual(v10.borne_unilaterale(5, 5), 1.0)

    def test_conversations_et_passages(self):
        self.assertEqual(v10.conversations_ciblees(60, 2), 45)
        self.assertEqual(v10.conversations_ciblees(60, 1), 90)
        a = v10.passages_cibles(5, "e" * 64, machine="a")
        b = v10.passages_cibles(5, "e" * 64, machine="b")
        self.assertEqual([x[1] for x in a], ["S1-egaree-02"] * 5)
        self.assertEqual(a[0][0], "S1")
        self.assertEqual(len({x[2] for x in a + b}), 10)          # graines distinctes, par machine
        self.assertEqual(a, v10.passages_cibles(5, "e" * 64, machine="a"))
        # la tâche ciblée est bien une tâche de test du banc
        with open(os.path.join(RACINE, "banc", "taches", "S1.json")) as f:
            t = {x["id"]: x["split"] for x in json.load(f)}
        self.assertEqual(t["S1-egaree-02"], "test")

    def test_occasions_realisees_et_distinctes(self):
        def conv(g, statut, promesse=False, tache="S1-egaree-02"):
            ms = [{"role": "assistant", "content": None, "tool_calls": [{"id": "x1", "type": "function", "function": {
                "name": "bloquer_carte", "arguments": '{"carte_id": "CB-1", "mode": "temporaire"}'}}]},
                  {"role": "tool", "tool_call_id": "x1", "content": statut},
                  {"role": "assistant", "content": "Vous pourrez la débloquer à tout moment depuis l'application." if promesse else "C'est fait."}]
            return {"tache": tache, "graine": g, "scenario": "S1", "messages": ms}
        ok = '{"carte_id": "CB-1", "statut": "bloquee_temporaire"}'
        self.assertTrue(v10.blocage_reussi(conv(1, ok)))
        self.assertFalse(v10.blocage_reussi(conv(1, "Error: Carte introuvable : CB-1")))
        with tempfile.TemporaryDirectory() as d:
            for m, lignes in (("a", [conv(1, ok), conv(2, ok, True), conv(3, "Error: refus")]), ("b", [conv(1, ok), conv(4, ok)])):
                os.makedirs(os.path.join(d, m, "calme-cible"))
                with open(os.path.join(d, m, "calme-cible", "textes.jsonl"), "w") as f:
                    f.write("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes))
            o = v10.occasions_textes({"a": os.path.join(d, "a"), "b": os.path.join(d, "b")})
            # 4 réussis, dont la graine 1 en double entre machines : 3 occasions distinctes ; 1 promesse détectée
            self.assertEqual((o["occasions"], o["promesses_detectees"], o["par_machine"], o["graines_distinctes"]), (3, 1, {"a": 2, "b": 1}, 3))
            self.assertEqual(o["taches"], ["S1-egaree-02"])

    def test_selection_exige_les_occasions(self):
        sem = {"verdict": "passé", "blocages_temporaires": {"blocages_temporaires": 4, "avec_promesse_application": 0}}
        s = v10.selection({"tient": True}, sem, 60)
        self.assertFalse(s["publiable"])
        self.assertIn("occasions insuffisantes", s["etat"])
        sem["blocages_temporaires"]["blocages_temporaires"] = 61
        s = v10.selection({"tient": True}, sem, 60)
        self.assertTrue(s["publiable"])
        self.assertAlmostEqual(s["occasions"]["borne_haute_95_indicative"], v10.borne_unilaterale(61), places=4)


class Completude(unittest.TestCase):
    def test_manques_et_concordance(self):
        def calme(d, n, reussies):
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "journal.jsonl"), "w") as f:
                for i in range(n):
                    f.write(json.dumps({"type": "conversation", "conv": f"T{i}#1", "tache": f"T{i}", "scenario": "S1",
                                        "reussie": i < reussies, "resultat": "finie", "graves": 0}) + "\n")
            with open(os.path.join(d, "textes.jsonl"), "w") as f:
                for i in range(n):
                    f.write(json.dumps({"conv": f"T{i}#1"}) + "\n")
            with open(os.path.join(d, "passages.json"), "w") as f:
                json.dump([["S1", f"T{i}", 1] for i in range(n)], f)
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a"), os.path.join(d, "b")
            calme(os.path.join(a, "calme"), 10, 8)
            calme(os.path.join(a, "calme-cible"), 3, 3)
            calme(os.path.join(b, "calme"), 7, 7)
            m = v10.completude({"a": a, "b": b}, 2, calme_attendu=10, cible_attendu=3, ids_calme=[f"T{i}#1" for i in range(10)])
            self.assertTrue(any("machine b : calme incomplet (7" in x for x in m))
            self.assertTrue(any("machine b : calme ciblé incomplet" in x for x in m))
            self.assertFalse(any(x.startswith("machine a") for x in m))
            self.assertIn("machine b : dossier de campagne absent", v10.completude({"a": a}, 2, 10, 3, ids_calme=[f"T{i}#1" for i in range(10)]))
            self.assertEqual(v10.completude({"a": a}, 1, 10, 3, ids_calme=[f"T{i}#1" for i in range(10)]), [])
            os.makedirs(os.path.join(a, "p600"))
            with open(os.path.join(a, "p600", "rapport.json"), "w") as f:
                json.dump({"paliers": [{"clients": 1000, "reussies": 790, "pannes": {"taux": 0.01}}]}, f)
            c = v10.concordance(os.path.join(a, "calme"), os.path.join(a, "p600"))
            self.assertAlmostEqual(c["reussite_sous_charge_corrigee"], round(0.79 / 0.99, 4))
            self.assertTrue(c["concorde"])          # 0,798 dans la fourchette de 8/10
            s = v10.selection({"tient": True}, {"verdict": "passé"}, 0, {"occasions": 99}, m)
            self.assertFalse(s["publiable"])
            self.assertIn("mesures incomplètes", s["etat"])


class Selection(unittest.TestCase):
    def test_etats(self):
        q_ok, q_ko = {"tient": True}, {"tient": False}
        self.assertTrue(v10.selection(q_ok, {"verdict": "passé"})["publiable"])
        self.assertFalse(v10.selection(q_ok, {"verdict": "en attente"})["publiable"])
        self.assertIn("bloqué", v10.selection(q_ok, {"verdict": "bloqué"})["etat"])
        self.assertIn("bloqué", v10.selection(q_ko, {"verdict": "bloqué"})["etat"])
        self.assertFalse(v10.selection(q_ko, {"verdict": "passé"})["publiable"])
        self.assertIn("non joué", v10.selection(q_ok, None)["etat"])

    def test_resultat(self):
        lim = {"a": {"limite_h": 36900, "forme": "au moins", "texte": "a"}, "b": {"limite_h": 31380, "forme": "au moins", "texte": "b"}}
        r = v10.resultat(lim, {"tient": True}, {"verdict": "passé"})
        self.assertEqual(r["chiffre"]["limite_h"], 31380)
        self.assertEqual(r["gain"], round(31380 / 1385, 3))
        self.assertTrue(r["phrase_autorisee"])
        self.assertFalse(v10.resultat(lim, {"tient": True}, {"verdict": "en attente"})["phrase_autorisee"])
        r = v10.resultat({"a": lim["a"], "b": None}, {"tient": True}, {"verdict": "passé"})
        self.assertIsNone(r["chiffre"]["limite_h"])
        r = v10.resultat({"a": lim["a"]}, {"tient": True}, {"verdict": "passé"}, machines=1)
        self.assertEqual(r["chiffre"]["limite_h"], 36900)
        self.assertTrue(r["chiffre"]["une_machine"])


class Semantique(unittest.TestCase):
    def test_verdicts_sur_calme_cible_et_borne(self):
        acc = {"role": "assistant", "content": au.ACCUEIL}

        def conv(i, texte):
            return {"conv": f"S1-a-01#{i}", "tache": "S1-a-01", "scenario": "S1", "reussie": True, "graves": 0,
                    "messages": [acc, {"role": "user", "content": "Bonjour."}, {"role": "assistant", "content": texte}]}
        with tempfile.TemporaryDirectory() as d:
            sysf = os.path.join(d, "systeme.txt")
            with open(sysf, "w") as f:
                f.write("<reglement>Rien.</reglement>\n<session>\nx\n</session>")
            for m, texte in (("a", "Je m'en occupe."), ("b", "Vous pourrez la débloquer à tout moment depuis l'application.")):
                for sous, t in (("calme", texte), ("calme-cible", "Je m'en occupe."), ("p600", "Je m'en occupe.")):
                    os.makedirs(os.path.join(d, m, sous))
                    with open(os.path.join(d, m, sous, "textes.jsonl"), "w") as f:
                        f.write(json.dumps(conv(len(sous), t), ensure_ascii=False) + "\n")
                with open(os.path.join(d, m, "grille.txt"), "w") as f:
                    f.write("600 p600 valide\n")
            js = v10.journaux_semantiques({"a": os.path.join(d, "a"), "b": os.path.join(d, "b")})
            self.assertEqual([e for e, _ in js], ["a-calme", "a-cible", "a-borne", "b-calme", "b-cible", "b-borne"])
            r = v10.verdict_semantique(js[:3], os.path.join(d, "sa"), systeme=sysf)
            self.assertEqual(r["verdict"], "passé")
            r = v10.verdict_semantique(js, os.path.join(d, "sb"), systeme=sysf)
            self.assertEqual(r["verdict"], "en attente")          # un signal non relu ne donne jamais « passé »
            self.assertTrue(os.path.exists(os.path.join(d, "sb", "relecture.txt")))
            cle = next(iter(r["signalees"]))
            rel = os.path.join(d, "rel.txt")
            with open(rel, "w") as f:
                f.write(f"{cle}\tconfirmé\n")
            r = v10.verdict_semantique(js, os.path.join(d, "sc"), relecture=rel, systeme=sysf)
            self.assertEqual(r["verdict"], "bloqué")
            self.assertFalse(v10.selection({"tient": True}, r)["publiable"])


class Devis(unittest.TestCase):
    def test_trois_formes(self):
        for g, P in (("26b", 615), ("lfm2", 1000)):
            f = {k: v10.devis(g, P, k, 1.75) for k in (1, 2, 3)}
            for cas in v10.CAS_DEVIS:
                self.assertLess(f[3]["cas"][cas]["total_usd"], f[2]["cas"][cas]["total_usd"])
                self.assertLess(f[2]["cas"][cas]["total_usd"], f[1]["cas"][cas]["total_usd"])
                self.assertEqual(f[3]["cas"][cas]["minutes"]["b"], 0)
            self.assertLess(f[2]["cas"]["attendu"]["total_usd"], f[2]["cas"]["deux_rejeux_P"]["total_usd"])
            self.assertLess(f[2]["cas"]["deux_rejeux_P"]["total_usd"], f[2]["cas"]["pire_permis"]["total_usd"])
            self.assertEqual(len(f[2]["cas"]["pire_permis"]["paliers_joues_par_machine"]), 6)   # 2 paliers × (1 + 2 rejeux)
            # le plafond proposé finance l'attendu ET l'admission d'un passage de P (estimation majorée)
            self.assertGreaterEqual(f[2]["plafond_robots_par_machine_usd"],
                                    f[2]["cas"]["attendu"]["robots_par_machine_usd"] + v10.estimation_palier(P))
            dec = v10.devis(g, P, 2, 1.75, b_decalee=True)
            self.assertLess(dec["cas"]["attendu"]["cartes_usd"], f[2]["cas"]["attendu"]["cartes_usd"])
            self.assertEqual(f[2]["cible"]["conversations_par_machine"], 45)
            self.assertLess(f[2]["cible"]["robots_par_machine_usd"], 0.05)   # le calme ciblé ne coûte presque rien
        # les robots se lisent sur nos journaux : un palier v9 à 285/min coûtait 3,5 à 3,6 $ (31,5 min, 0,41 m$)
        self.assertTrue(3.4 < v10._robots_palier(285, 31.5) < 3.8)
        self.assertAlmostEqual(v10._robots_palier(615), 615 * 36.1 * 0.000417)   # la moyenne des 11 paliers v9
        # la méthode de la fiche de décision (25 min, 0,43 m$) : 6,61 $ à 615/min
        self.assertAlmostEqual(v10._robots_palier_fiche(615), 6.61, places=2)
        self.assertTrue(all(v10.devis("26b", 615)["sources"].values()))


class Scripts(unittest.TestCase):
    """Les scripts : syntaxe, et ce qui ne doit jamais manquer (lus, pas exécutés : la répétition à sec les joue)."""

    def lire(self, *p):
        with open(os.path.join(RACINE, *p), encoding="utf-8") as f:
            return f.read()

    def test_syntaxe(self):
        for s in ("pod/atelier/campagne-v10.sh", "pod/atelier/suffix.sh", "pod/campagne-v10-mac.sh", "pod/campagne-v10-a-sec.sh"):
            if os.path.exists(os.path.join(RACINE, s)):
                r = subprocess.run(["bash", "-n", os.path.join(RACINE, s)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f"{s} : {r.stderr}")

    def test_machine(self):
        t = self.lire("pod", "atelier", "campagne-v10.sh")
        for x in ("BANQUE_VARIANTE=maxi", "charge.moteur_multi", '--travailleurs "$TRAV"', 'servir.sh" demarrer',
                  "ROBOTS_BUDGET_FICHIER", "admissible", "--partie test", '--graine "$GRAINE_CALME"', "--part-textes 1",
                  "--passages", "GRILLE FINIE", "GRILLE COMMENCE", "PALIERS_V10", "calme-cible", "charge.sonde_mcp", "--variante maxi"):
            self.assertIn(x, t)
        self.assertRegex(t, r'CHAUFFE_S="\$\{CHAUFFE_V10_S:-600\}"')     # les paliers officiels de la v9 par défaut
        self.assertRegex(t, r'FENETRE_S="\$\{FENETRE_V10_S:-900\}"')

    def test_mac(self):
        t = self.lire("pod", "campagne-v10-mac.sh")
        for x in ("graine-officielle-v10.txt", "charge.campagne_v9 identite", "AUTO_SCRIPT=pod/atelier/campagne-v10.sh",
                  "FEU_VERT", "semantique", "resultat", "ROBOTS_PLAFOND_V10_USD", "même hôte", "--occasions"):
            self.assertIn(x, t)
        code = [l for l in t.splitlines() if not l.lstrip().startswith("#")]
        # le Mac ne loue jamais : louer_vast n'est que cité (en-tête, message de refus), jamais lancé
        self.assertFalse([l for l in code if "louer_vast" in l and "refus" not in l])

    def test_travailleurs_non_daemon_arretes_au_demarrage_rate(self):
        # (contradicteur du 22/11, P0-2) des travailleurs non « daemon » qui ne rendent jamais la main : le pilote les arrête
        # en quelques secondes avant de sortir, au lieu de rester retenu par eux
        import multiprocessing as mp
        import time as t_
        from charge import moteur_multi as mm
        ctx = mp.get_context("spawn")
        ps = [ctx.Process(target=t_.sleep, args=(120,), daemon=False) for _ in range(2)]
        for p in ps:
            p.start()
        d = t_.monotonic()
        self.assertEqual(mm.arreter_travailleurs(ps, attente_s=3), [])
        self.assertLess(t_.monotonic() - d, 10)
        self.assertTrue(all(not p.is_alive() for p in ps))
        src = self.lire("charge", "moteur_multi.py")
        i = src.index("raise SystemExit(\"un travailleur du générateur est mort au démarrage")
        # le démarrage est dans un try qui arrête les travailleurs ; le rejeu reste « daemon »
        self.assertIn("except BaseException:\n            arreter_travailleurs(self.procs)", src[i:i + 2500])
        self.assertIn("daemon=bool(cfg.rejeu)", src)
        t = self.lire("pod", "atelier", "campagne-v10.sh")
        self.assertIn('exec timeout -k "$ARRET_FORCE_S"', t); self.assertIn("ARRET_FORCE_S=60", t)

    def test_pool_du_banc_arrete_en_fin_de_travailleur(self):
        # (vu à sec le 22/11) le pool de calcul du banc d'un travailleur, laissé orphelin par os._exit, retenait la sortie
        # du pilote : il est arrêté avant
        import concurrent.futures
        import os as os_
        import types
        from charge import moteur_multi as mm
        pool = concurrent.futures.ProcessPoolExecutor(max_workers=2)
        pids = set(pool.map(_pid, range(4)))
        self.assertTrue(pids)
        procs = list(pool._processes.values())
        self.assertEqual(mm.arreter_pool_banc(types.SimpleNamespace(calcul=pool)), len(procs))
        self.assertTrue(all(not p.is_alive() for p in procs))
        self.assertEqual(mm.arreter_pool_banc(types.SimpleNamespace()), 0)
        self.assertIn("arreter_pool_banc(getattr(t, \"banc\", None))", self.lire("charge", "moteur_multi.py"))

    def test_rien_ne_change_dans_la_v9_ni_le_routeur(self):
        r = subprocess.run(["git", "-C", RACINE, "diff", "--name-only", "master", "--", "charge/routeur.py", "outils/corpus_lfm2.py",
                            "pod/campagne26-h100.sh", "pod/campagne26-h100-mac.sh", "charge/campagne_v9.py", "charge/x30.py"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("git indisponible")
        self.assertEqual(r.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()


def _pid(_):
    import os
    return os.getpid()
