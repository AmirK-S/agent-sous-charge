"""Les règles de la campagne v9 (charge/campagne_v9.py, banc/PROTOCOLE.md, bloc v9), une par test.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_campagne_v9
"""
import copy
import json
import os
import tempfile
import unittest

from charge import campagne_v9 as v9
from charge.capacite_robots import palier_tenu

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IND = sorted(v9._independantes())


def essai(*paliers):
    """capacite-robots.json : (débit demandé, envoyés, réussis)."""
    return {"essais": [{"fournisseur": "openai,azure,amazon-bedrock",
                        "paliers": [{"debit_demande_s": d, "envoyes": e, "reussis": r} for d, e, r in paliers]}]}


def calme(dossier, lignes):
    """Un faux calme : lignes (passage, tâche, scénario, réussie, graves)."""
    os.makedirs(dossier, exist_ok=True)
    with open(os.path.join(dossier, "journal.jsonl"), "w") as f:
        f.write(json.dumps({"type": "seance"}) + "\n")
        for k, (conv, t, s, ok, g) in enumerate(lignes):
            f.write(json.dumps({"type": "conversation", "numero": k, "conv": conv, "tache": t, "scenario": s,
                                "resultat": "finie", "reussie": ok, "graves": g}) + "\n")
    return dossier


class TestGrille(unittest.TestCase):
    def test_sept_debits_de_085_a_115(self):
        self.assertEqual(v9.grille(333), [283, 300, 316, 333, 350, 366, 383])
        self.assertEqual(v9.grille(417), [354, 375, 396, 417, 438, 459, 480])

    def test_centre_est_L(self):
        for L in (40, 205, 375):
            self.assertEqual(v9.grille(L)[3], L)

    def test_L_trop_petit_ou_absent_refuse(self):
        for L in (0, None, 6):
            with self.assertRaises(ValueError):
                v9.grille(L)

    def test_L_lu_dans_le_protocole(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write("bla\n- **`L_FINALE = A_REMPLIR`** clients/min\n- `ADAPTATEUR_26_SHA256 = aucun`\n")
        self.assertEqual(v9.lire_l_finale(f.name), "A_REMPLIR")
        self.assertEqual(v9.lire_adaptateur(f.name), "aucun")
        os.unlink(f.name)

    def test_le_vrai_protocole_porte_les_deux_lignes(self):
        p = os.path.join(RACINE, "banc", "PROTOCOLE.md")
        self.assertTrue(v9.lire_l_finale(p))
        self.assertTrue(v9.lire_adaptateur(p))


class TestCapacite(unittest.TestCase):
    def test_rampe_jusqu_a_13_fois_le_besoin(self):
        r = v9.paliers_capacite(480)
        debits = [float(x.split(":")[0]) for x in r.split(",")]
        self.assertEqual(len(debits), 6)
        self.assertAlmostEqual(debits[-1], 1.3 * 480 / 60 * 4.66, places=1)    # 48,5 appels/s à 480/min
        self.assertEqual(debits, sorted(debits))

    def test_une_rampe_tenue_rend_toute_la_grille_jouable(self):
        # le dernier palier est arrondi par excès : tenu jusqu'au bout, il tient d7 (17/11 : 4,64 < 4,6436 donnait 44 sur 46)
        for L in (40, 333, 375, 417):
            g = v9.grille(L)
            r = v9.paliers_capacite(g[-1])
            paliers = [(float(x.split(":")[0]), 1000, 1000) for x in r.split(",")]
            self.assertTrue(v9.plafond(essai(*paliers), g)["tout_jouable"], (L, r))

    def test_sans_feu_vert_le_besoin_double(self):
        a = float(v9.paliers_capacite(400).split(",")[-1].split(":")[0])
        b = float(v9.paliers_capacite(400, multiplicateur=2).split(",")[-1].split(":")[0])
        self.assertAlmostEqual(b, 2 * a, places=1)

    def test_palier_tenu_a_99_pc(self):
        self.assertTrue(palier_tenu({"envoyes": 1000, "reussis": 990}))
        self.assertFalse(palier_tenu({"envoyes": 1000, "reussis": 989}))
        self.assertFalse(palier_tenu({"envoyes": 0, "reussis": 0}))

    def test_tenu_est_le_plus_haut_palier_a_99_pc(self):
        self.assertEqual(v9.tenu(essai((10, 450, 450), (20, 900, 899), (30, 1350, 1200))), 20)
        self.assertEqual(v9.tenu(None), 0)

    def test_toute_la_grille(self):
        p = v9.plafond(essai((50, 2000, 2000)), "grille:283,300,316,333,350,366,383")
        self.assertTrue(p["tout_jouable"] and p["centre_jouable"])
        self.assertEqual(p["plafond"], 383)

    def test_plafond_dans_la_grille(self):
        # 40 appels/s tenus : 40 / (1,3 × 4,66 / 60) = 396/min ; la grille de L = 417 s'arrête à 396
        p = v9.plafond(essai((40, 2000, 2000), (48, 2000, 1500)), v9.grille(417))
        self.assertEqual(p["plafond"], 396)
        self.assertFalse(p["centre_jouable"])           # 396 < 417 : le centre est hors de portée
        p = v9.plafond(essai((45, 2000, 2000)), v9.grille(417))
        self.assertEqual(p["plafond"], 438)
        self.assertTrue(p["centre_jouable"] and not p["tout_jouable"])

    def test_centre_hors_de_portee_arret(self):
        p = v9.plafond(essai((5, 100, 100)), v9.grille(333))
        self.assertFalse(p["centre_jouable"])
        self.assertIn("arrêt propre", p["texte"])

    def test_deux_machines_a_la_fois(self):
        p1 = v9.plafond(essai((45, 2000, 2000)), v9.grille(333))
        p2 = v9.plafond(essai((45, 2000, 2000)), v9.grille(333), multiplicateur=2)
        self.assertTrue(p1["tout_jouable"])
        self.assertFalse(p2["centre_jouable"])          # 45 / 2 ne tient pas 333/min avec la marge


class TestLimitePubliee(unittest.TestCase):
    def marche(self, d, joues, limite, plafond=None):
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "grille.txt"), "w").write("".join(f"{x} p{x} {e}\n" for x, e in joues))
        json.dump({"limite_tour_p95_10s": limite}, open(os.path.join(d, "limite.json"), "w"))
        if plafond:
            open(os.path.join(d, "plafond-instrument.txt"), "w").write(f"{plafond[0]} {plafond[1]}\n")
        return v9.limite_publiee(d)

    def test_formes(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.marche(f"{t}/a", [(333, "valide"), (350, "rejete")],
                            {"limite": 20500.0, "methode": "linéaire, depuis le plus haut palier validé, tour p95"})
            self.assertEqual(r["forme"], "valeur")
            r = self.marche(f"{t}/b", [(333, "valide"), (350, "valide")],
                            {"limite": 21000.0, "methode": "au moins le dernier palier validé"}, plafond=(366, 350))
            self.assertEqual(r["forme"], "au moins, limitée par l'instrument")
            self.assertIn("au moins 21000", r["texte"])
            r = self.marche(f"{t}/c", [(333, "valide"), (383, "valide")], {"limite": 22980.0, "methode": "au moins le dernier palier validé"})
            self.assertEqual(r["forme"], "au moins, hors grille")
            r = self.marche(f"{t}/d", [(333, "rejete"), (283, "rejete")], {"limite": None, "methode": "aucun palier validé"})
            self.assertEqual(r["forme"], "moins de d1")
            self.assertIn("16980", r["texte"])

    def test_plus_bas_des_deux(self):
        a = {"limite_h": 21000.0, "forme": "au moins, limitée par l'instrument", "texte": "au moins 21000"}
        b = {"limite_h": 20000.0, "forme": "valeur", "texte": "20000"}
        r = v9.plus_bas({"a": a, "b": b})
        self.assertEqual((r["limite_h"], r["machine"], r["forme"]), (20000.0, "b", "valeur"))
        self.assertAlmostEqual(r["ecart_entre_machines"], 0.05)
        self.assertIsNone(v9.plus_bas({"a": a, "b": None})["limite_h"])


class TestQualite(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        s = next(x for x in IND if x.startswith("W1"))   # une tâche indépendante (W1) ; « S1-perte-02 », sœur du dév.
        self.lignes = [(f"S1-perte-02#{k}", "S1-perte-02", "S1", True, 0) for k in range(50)] + \
                      [(f"{s}#{k}", s, s.split("-")[0], True, 0) for k in range(50)]

    def test_moities_publiees_a_part(self):
        L = copy.deepcopy(self.lignes)
        for k in range(10):
            L[50 + k] = L[50 + k][:3] + (False, 0)
        m = v9.moities(calme(f"{self.t}/f", L))
        self.assertEqual((m["soeurs"]["reussies"], m["independantes"]["reussies"], m["total"]["reussies"]), (50, 40, 90))

    def test_appariement_et_paire_la_plus_defavorable(self):
        ref1 = calme(f"{self.t}/r1", self.lignes)
        r2 = copy.deepcopy(self.lignes); r2[0] = r2[0][:3] + (False, 0)
        ref2 = calme(f"{self.t}/r2", r2)
        fin = copy.deepcopy(self.lignes)
        for k in range(4):               # 4 perdues sur 100 contre ref1 (−4 points), 3 contre ref2
            fin[k] = fin[k][:3] + (False, 0)
        q = v9.qualite({"a": calme(f"{self.t}/fa", fin)}, {"b2": ref1, "a4": ref2})
        self.assertEqual(q["paire_la_plus_defavorable"], "a-contre-b2")
        self.assertEqual(q["ecart_le_plus_defavorable_points"], -4.0)
        self.assertFalse(q["tient"])     # une paire sous −3 suffit
        self.assertEqual(q["paires"]["a-contre-a4"]["total"]["ecart_points"], -3.0)
        self.assertEqual(q["paires"]["a-contre-b2"]["soeurs"]["ecart_points"], -8.0)
        self.assertEqual(q["paires"]["a-contre-b2"]["independantes"]["ecart_points"], 0.0)

    def test_tient_et_signale_la_moitie_independante(self):
        ref = calme(f"{self.t}/r", self.lignes)
        fin = copy.deepcopy(self.lignes)
        for k in (50, 51):               # −2 au total, mais −4 sur la moitié indépendante
            fin[k] = fin[k][:3] + (False, 0)
        q = v9.qualite({"a": calme(f"{self.t}/fa", fin)}, {"b2": ref})
        self.assertTrue(q["tient"])
        self.assertEqual(q["moitie_independante_sous_le_seuil"], ["a-contre-b2"])

    def test_plancher_par_scenario(self):
        ref = calme(f"{self.t}/r", self.lignes)
        fin = copy.deepcopy(self.lignes)
        for k in range(26):              # S1 à 24/50 : sous 50 %
            fin[k] = fin[k][:3] + (False, 0)
        q = v9.qualite({"a": calme(f"{self.t}/fa", fin)}, {"b2": ref})
        self.assertFalse(q["tient"])
        self.assertEqual(q["planchers"]["a"]["scenarios_sous_50"], ["S1"])

    def test_passages_non_communs_hors_paires(self):
        ref = calme(f"{self.t}/r", self.lignes[:80])
        q = v9.qualite({"a": calme(f"{self.t}/fa", self.lignes)}, {"b2": ref})
        self.assertEqual(q["paires"]["a-contre-b2"]["total"]["communs"], 80)
        self.assertEqual(q["paires"]["a-contre-b2"]["hors_paires"], {"finale": 20, "reference": 0})


class TestIdentite(unittest.TestCase):
    attendu = json.load(open(os.path.join(RACINE, "banc", "reference-v8.json")))

    def test_head_rend_la_reference_v8(self):
        r = v9.identite(self.attendu, {})
        self.assertTrue(r["identique"], r["ecarts"])

    def test_un_changement_est_vu(self):
        a = copy.deepcopy(self.attendu)
        a["robot"]["empreinte_prompt"] = "0000"
        a["fichiers_sha256"]["banc/taches/S1.json"] = "0" * 64
        r = v9.identite(a, {})
        self.assertFalse(r["identique"])
        self.assertEqual(len(r["ecarts"]), 2)

    def test_reference_absente(self):
        r = v9.identite(self.attendu, {"b2": tempfile.mkdtemp()})
        self.assertFalse(r["identique"])
        self.assertIn("calme v8 absent", r["ecarts"][0])

    @unittest.skipUnless(os.path.isdir(os.path.expanduser("~/.cache/agent-sous-charge/seances/campagne-h100-20261116-1350-b2")),
                         "journaux v8 absents de ce Mac")
    def test_les_vrais_journaux_v8(self):
        s = os.path.expanduser("~/.cache/agent-sous-charge/seances/campagne-h100-20261116-1350-")
        r = v9.identite(self.attendu, {"b2": s + "b2/m1-reference", "a4": s + "a4/m1-reference"})
        self.assertTrue(r["identique"], r["ecarts"])


if __name__ == "__main__":
    unittest.main()
