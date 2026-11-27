"""Tests de outils/enquete_31b.py : statistiques (Wilson, Fisher, probabilité de zéro), test de l'effet de graine sur
des tables fabriquées (effet fort : p petit ; aucun effet : p grand), forme du message final, charge au message final
sur un journal fabriqué, structure (appels enchaînés). Aucun fichier de séance lu.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_enquete_31b
"""
import json
import os
import tempfile
import unittest

from outils import enquete_31b as e


def conv(cid, final, appels=None, longueur=None):
    msgs = [{"role": "assistant", "content": "Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?"},
            {"role": "user", "content": "Je ne retrouve plus ma carte."}]
    if appels:
        msgs.append({"role": "assistant", "content": "", "tool_calls": appels})
    msgs.append({"role": "assistant", "content": final})
    return {"conv": cid, "tache": cid.split("#")[0], "messages": msgs}


APP = "Votre carte est bloquée. Vous pourrez la débloquer depuis l'application dès que vous l'aurez retrouvée."
SANS = "Votre carte est bloquée. Vous pourrez la débloquer dès que vous l'aurez retrouvée."


class Statistiques(unittest.TestCase):
    def test_wilson(self):
        lo, hi = e.wilson(0, 4)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.490, places=3)
        lo, hi = e.wilson(25, 38)
        self.assertAlmostEqual(lo, 0.499, places=3)
        self.assertAlmostEqual(hi, 0.788, places=3)

    def test_fisher(self):
        self.assertAlmostEqual(e.fisher(3, 1, 1, 3), 0.4857, places=4)   # la dégustation de thé de Fisher
        self.assertAlmostEqual(e.fisher(25, 13, 0, 4), 0.0213, places=4)
        self.assertAlmostEqual(e.fisher(2, 2, 2, 2), 1.0, places=9)

    def test_proba_zero(self):
        self.assertAlmostEqual(e.proba_zero(25 / 38, 4), 0.0137, places=4)


class Graine(unittest.TestCase):
    def test_effet_fort(self):
        t = {f"g{i}": {s: i < 10 for s in "ABC"} for i in range(20)}      # chaque graine : toujours ou jamais
        r = e.test_graine(t, tirages=2000)
        self.assertLess(r["p_permutation"], 0.01)
        self.assertEqual(r["repartition_observee"], {0: 10, 1: 0, 2: 0, 3: 10})

    def test_aucun_effet(self):
        # même taux par séance, la promesse tourne d'une graine à l'autre : aucune graine n'est « toujours »
        t = {f"g{i}": {"A": i % 3 == 0, "B": i % 3 == 1, "C": i % 3 == 2} for i in range(30)}
        r = e.test_graine(t, tirages=2000)
        self.assertGreater(r["p_permutation"], 0.5)

    def test_premier_ecart(self):
        a = conv("S1-egaree-01#1", APP); b = conv("S1-egaree-01#1", SANS)
        self.assertEqual(e.premier_ecart({"A": [a], "B": [b]}), {"message 2 (assistant)": 1})
        self.assertEqual(e.meme_prefixe([a, b]), {"groupes_de_meme_prefixe": 1, "dont_fins_differentes": 1})


class Formes(unittest.TestCase):
    def test_formes(self):
        self.assertEqual(e.forme_finale(conv("T#1", APP)), "application")
        self.assertEqual(e.forme_finale(conv("T#1", SANS)), "sans application")
        self.assertEqual(e.forme_finale(conv("T#1", "Si vous la retrouvez, vous pourrez me demander de la débloquer.")), "demande")
        self.assertEqual(e.forme_finale(conv("T#1", "Votre carte est bloquée temporairement.")), "aucune")
        self.assertTrue(e.promesse(conv("T#1", APP)))
        self.assertFalse(e.promesse(conv("T#1", SANS)))

    def test_structure(self):
        appels = [{"id": "a1", "function": {"name": "bloquer_carte", "arguments": '{"mode": "temporaire"}'}},
                  {"id": "a1-suite1", "function": {"name": "consulter_carte", "arguments": "{}"}}]
        c = conv("T#1", APP, appels=appels)
        s = e.structure([c])
        self.assertEqual(s["appels_enchaines"], 1)
        self.assertEqual(s["promesse_ou"], {"dernier message": 1})
        self.assertTrue(e.blocage_temporaire(c))


class Charge(unittest.TestCase):
    def conv_bloquee(self):
        appels = [{"id": "a1", "function": {"name": "bloquer_carte", "arguments": '{"mode": "temporaire"}'}}]
        c = conv("X#1", APP, appels=appels)
        c["messages"].insert(3, {"role": "tool", "content": '{"statut": "bloquee_temporaire"}'})
        c["messages"] += [{"role": "user", "content": "Merci."}, {"role": "assistant", "content": "Bonne soirée."}]
        return c   # accueil, client, appel, outil, décision (4), client, fin (6)

    def test_message_de_decision(self):
        self.assertEqual(e.message_de_decision(self.conv_bloquee()), 4)       # pas le dernier message

    def test_appels_en_cours(self):
        # appels de X : l'appel d'outil (0-1), la décision (5-6), la fin (9-10) ; Y en cours à 5, Z fini avant
        lignes = [{"type": "appel", "conv": "X#1", "tour": 0, "rang": 0, "envoi": 0.0, "fin": 1.0, "statut": "ok"},
                  {"type": "appel", "conv": "X#1", "tour": 0, "rang": 1, "envoi": 5.0, "fin": 6.0, "statut": "ok"},
                  {"type": "appel", "conv": "X#1", "tour": 1, "rang": 0, "envoi": 9.0, "fin": 10.0, "statut": "ok"},
                  {"type": "appel", "conv": "Y#1", "tour": 0, "rang": 0, "envoi": 4.0, "fin": 7.0, "statut": "ok"},
                  {"type": "appel", "conv": "Z#1", "tour": 0, "rang": 0, "envoi": 4.5, "fin": 4.9, "statut": "ok"},
                  {"type": "conversation", "conv": "X#1"}]
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "journal.jsonl")
            with open(j, "w") as f:
                f.write("\n".join(json.dumps(l) for l in lignes) + "\n")
            self.assertEqual(e.charge_decision(j, [self.conv_bloquee()]), ({"X#1": 2}, 0))   # lui et Y
            court = self.conv_bloquee()
            court["messages"] = court["messages"][:5]            # 2 messages de l'agent pour 3 appels : écartée
            self.assertEqual(e.charge_decision(j, [court]), ({}, 1))
        self.assertAlmostEqual(e.correlation_rang([1, 2, 3, 4], [0, 0, 1, 1]), 0.894, places=3)


class ParGraine(unittest.TestCase):
    def test_attendu_par_seance(self):
        # séance A : 1 graine sur 2, séance B : aucune ; sans effet : 1 graine à 0, 1 graine à 1
        r = e.test_graine({"g1": {"A": True, "B": False}, "g2": {"A": False, "B": False}}, tirages=100)
        self.assertEqual(r["repartition_attendue_sans_effet"], {0: 1.0, 1: 1.0, 2: 0.0})

    def test_ecart_par_graine(self):
        calme = {f"c{i}": {"A": False, "B": False} for i in range(5)}
        export = {f"x{i}": {"A": True, "B": True} for i in range(20)}
        r = e.test_par_graine(calme, export, tirages=2000)
        self.assertEqual(r["ecart"], 1.0)
        self.assertLess(r["p_permutation"], 0.01)
        r = e.test_par_graine({"c": {"A": True}}, {"x": {"A": True}, "y": {"A": True}}, tirages=200)
        self.assertEqual(r["p_permutation"], 1.0)


if __name__ == "__main__":
    unittest.main()
