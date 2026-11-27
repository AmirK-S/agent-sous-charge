"""Tests du noyau d'E2 (statistiques, calendrier, réflexion, classement des erreurs, analyse d'un palier).

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_noyau -v
"""
import asyncio
import collections
import errno
import json
import math
import os
import random
import tempfile
import unittest

from charge import analyse, calendrier as cal, reflexion
from charge.faux_banc import FauxBanc
from charge.modele import _descripteurs_epuises
from charge.moteur import stable
from charge.robots import RobotScripte
from charge.stats import clopper_pearson, depassements_toleres, quantile


class TestStats(unittest.TestCase):
    def test_quantile_rang_le_plus_proche(self):
        self.assertEqual(quantile(range(1, 101), .95), 95)
        self.assertEqual(quantile([3, 1, 2], .5), 2)
        self.assertEqual(quantile([1, 2, math.inf], .95), math.inf)
        self.assertIsNone(quantile([], .5))

    def test_arret_anticipe_comme_fable(self):
        # Table de la relecture de Fable (§5.1) : 600 → 0, 1 200 → 4, 2 016 → 10, 3 000 → 17, 6 000 → 42.
        self.assertEqual([depassements_toleres(n) for n in (600, 1200, 2016, 3000, 6000)], [0, 4, 10, 17, 42])
        self.assertEqual(depassements_toleres(458), -1)  # trop peu d'appels pour certifier un p99
        self.assertEqual(depassements_toleres(459), 0)

    def test_clopper_pearson(self):
        lo, hi = clopper_pearson(0, 100)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.0362, places=3)
        lo, hi = clopper_pearson(1, 170)
        self.assertLess(lo, 1 / 170)
        self.assertGreater(hi, 1 / 170)


class TestCalendrier(unittest.TestCase):
    TACHES = {s: [f"{s}-{i}" for i in range(5)] for s in cal.SCENARIOS}

    def test_blocs_de_six(self):
        t = cal.Tirages(cal.GRAINE_DEV, self.TACHES)
        clients = [t.client_suivant() for _ in range(60)]
        for b in range(10):
            self.assertEqual(sorted(c[1] for c in clients[6 * b:6 * b + 6]), sorted(cal.SCENARIOS))

    def test_tirages_communs_entre_debits(self):
        a = cal.calendrier(cal.Tirages(7, self.TACHES), [(2.0, 0, 3600)])
        b = cal.calendrier(cal.Tirages(7, self.TACHES), [(8.0, 0, 3600)])
        self.assertEqual([(x.scenario, x.tache, x.graine) for x in a], [(x.scenario, x.tache, x.graine) for x in b[:len(a)]])
        self.assertNotEqual([x.prevu_s for x in a[:5]], [x.prevu_s for x in b[:5]])

    def test_debit_de_poisson(self):
        a = cal.calendrier(cal.Tirages(3, self.TACHES), [(10.0, 0, 6000)])
        self.assertAlmostEqual(len(a) / 1000, 1.0, delta=0.05)  # 10 par minute sur 100 minutes
        ecarts = [y.prevu_s - x.prevu_s for x, y in zip(a, a[1:])]
        cv = (sum((e - 6) ** 2 for e in ecarts) / len(ecarts)) ** .5 / 6
        self.assertAlmostEqual(cv, 1.0, delta=0.08)  # exponentielle : écart type = moyenne

    def test_graine_officielle(self):
        d = tempfile.mkdtemp()
        g, e = cal.tirer(d, "essai")
        self.assertEqual(cal.empreinte(g), e)
        self.assertEqual(cal.lire_graine("essai", d), g)
        with self.assertRaises(SystemExit):
            cal.tirer(d, "essai")  # une graine officielle ne se retire pas


class TestReflexionEtRobots(unittest.TestCase):
    def test_temps_g4(self):
        r = random.Random(1)
        t = reflexion.temps(r, "un " * 238, "deux " * 36)
        self.assertTrue(60 + 60 + 2 <= t <= 60 + 60 + 5)
        self.assertEqual(reflexion.temps(r, "x", "y", "aucun"), 0)

    def test_robots_scriptes(self):
        banc = FauxBanc()
        attendus = {"S1": 6, "S2": 4, "S3": 5, "W1": 8, "W2": 9, "W3": 7}
        for s, n in attendus.items():
            t = next(x for x in banc.taches("dev") if x.scenario == s)
            conv = asyncio.run(banc.ouvrir(t, 42))
            r = RobotScripte(conv)
            msgs = [asyncio.run(r.premier_message())]
            while not msgs[-1].fin:
                msgs.append(asyncio.run(r.repondre("ok")))
            self.assertEqual(len(msgs) - 1, n, s)
            self.assertNotIn("{", msgs[1].texte)

    def test_clients_uniques(self):
        banc = FauxBanc()
        t = banc.taches("dev")[0]
        a, b = asyncio.run(banc.ouvrir(t, 1)), asyncio.run(banc.ouvrir(t, 2))
        self.assertNotEqual(banc.messages_initiaux(a)[1], banc.messages_initiaux(b)[1])
        self.assertEqual(banc.messages_initiaux(a)[0], banc.messages_initiaux(b)[0])  # règlement partagé


class TestClassementErreurs(unittest.TestCase):
    def test_selon_qui_leve_pas_selon_le_texte(self):
        e = OSError(errno.EMFILE, "Too many open files")
        enveloppe = RuntimeError("openrouter RateLimitError")  # le texte ne décide de rien
        enveloppe.__cause__ = e
        self.assertTrue(_descripteurs_epuises(enveloppe))
        self.assertFalse(_descripteurs_epuises(RuntimeError("openrouter RateLimitError")))


class TestStable(unittest.TestCase):
    def test_montee_puis_plateau(self):
        montee = [(t, t // 2, t / 400) for t in range(0, 120)]
        self.assertFalse(stable(montee, 119, 60))
        plateau = [(t, 50 + (t % 3), 0.3) for t in range(0, 200)]
        self.assertTrue(stable(plateau, 199, 60))


def journal_synthetique(durees_moitie_2=1.0, raccroche=False, manque_fin=False, instrument=False):
    """Un palier fabriqué à la main : 20 clients dans la fenêtre [100, 200), deux tours chacun."""
    L = [{"type": "seance", "config": {"paliers": [6]}},
         {"type": "palier", "palier": 0, "evenement": "chauffe", "t": 0, "debit": 6},
         {"type": "palier", "palier": 0, "evenement": "fenetre", "t": 100, "debit": 6},
         {"type": "palier", "palier": 0, "evenement": "fin_fenetre", "t": 200, "debit": 6},
         {"type": "palier", "palier": 0, "evenement": "fin_vidage", "t": 300}]
    for n in range(20):
        p = 100 + 5 * n
        L.append({"type": "prevue", "numero": n, "palier": 0, "prevu": p, "scenario": "S1", "tache": "x", "graine": n, "fenetre": 0})
        conv = f"c{n}"
        for k in range(2):
            debut = p + 2 + 3 * k
            d = (1.0 + 0.1 * (n % 10)) * (1.0 if debut < 150 else durees_moitie_2)
            res = "raccroche" if (raccroche and n == 19 and k == 1) else "ok"
            L.append({"type": "tour", "conv": conv, "numero": n, "tour": k, "prevu": debut, "envoi": debut + 0.001,
                      "retard_envoi": 0.001, "retard_robot": 0.0, "fin": debut + d, "duree": d, "appels": 2, "resultat": res})
            for r in range(2):
                L.append({"type": "appel", "conv": conv, "tour": k, "rang": r, "prevu": debut + r, "envoi": debut + r + 0.001,
                          "premier": debut + r + 0.2, "fin": debut + r + 0.5, "tokens_entree": 1000, "tokens_cache": 800 if k else 600,
                          "generes": 30, "statut": "ok"})
        if manque_fin and n == 3:
            continue
        resultat = "instrument" if (instrument and n == 4) else ("raccroche" if raccroche and n == 19 else "finie")
        L.append({"type": "conversation", "numero": n, "conv": conv, "palier": 0, "fenetre": 0, "prevu": p, "fin": p + 30,
                  "resultat": resultat, "reussie": True, "graves": 0})
    for t in range(0, 300):
        L.append({"type": "sonde", "src": "vllm", "t": t, "waiting": 0 if t < 150 else (0 if durees_moitie_2 == 1 else t / 10), "kv": 0.2})
        L.append({"type": "sonde", "src": "vol", "t": t, "exces": 0, "exces_consecutifs": 0, "conversations_ouvertes": 6,
                  "age_plus_vieille_attente": 0.0})
        L.append({"type": "sonde", "src": "carte", "t": t, "frequence_sm_mhz": 1980})
        L.append({"type": "sonde", "src": "cpu", "t": t, "retard_boucle_s": 0.001, "cpu_generateur": 5.0})
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "journal.jsonl")
    with open(chemin, "w") as f:
        for l in L:
            f.write(json.dumps(l) + "\n")
    return chemin


class TestAnalyse(unittest.TestCase):
    def test_chiffres_a_la_main(self):
        p = analyse.analyser(journal_synthetique())["paliers"][0]
        # 40 tours : durées 1,0 + 0,1 × (n mod 10), quatre fois chacune ; rang ceil(0,95 × 40) = 38 → 1,9 s
        self.assertEqual(p["clients"], 20)
        self.assertEqual(p["tours"]["nombre"], 40)
        self.assertAlmostEqual(p["tours"]["p95_s"], 1.9, places=6)
        self.assertEqual(p["premier_token"]["appels"], 80)
        self.assertEqual(p["pannes"]["nombre"], 0)
        self.assertTrue(p["conditions"]["regime_stable"])
        self.assertFalse(p["conditions"]["premier_token_p99"])  # 80 appels : trop peu pour certifier un p99
        self.assertEqual(p["cache"]["tokens_prefixe_partage"], 600)
        self.assertEqual(p["cache"]["part_au_dela_du_prefixe"], 0.0)

    def test_non_finie_et_raccroche_sont_des_pannes(self):
        p = analyse.analyser(journal_synthetique(raccroche=True, manque_fin=True))["paliers"][0]
        self.assertEqual(p["resultats"].get("non_finie"), 1)
        self.assertEqual(p["resultats"].get("raccroche"), 1)
        self.assertEqual(p["pannes"]["nombre"], 2)
        self.assertEqual(p["tours"]["max_s"], "inf")
        self.assertEqual(p["tours"]["raccroches"], 1)

    def test_instrument_fait_rejouer(self):
        p = analyse.analyser(journal_synthetique(instrument=True))["paliers"][0]
        self.assertTrue(p["a_rejouer"])
        self.assertFalse(p["valide"])
        self.assertEqual(p["pannes"]["nombre"], 0)  # une panne du robot n'est pas une panne du système

    def test_derive_mord(self):
        p = analyse.analyser(journal_synthetique(durees_moitie_2=3.0))["paliers"][0]
        self.assertFalse(p["derive"]["tour_p95_s"]["tenu"])
        self.assertFalse(p["derive"]["attente"]["tenu"])
        self.assertFalse(p["conditions"]["regime_stable"])

    def test_interpolation(self):
        r = analyse.interpoler_limite([(400, 6.0), (500, 8.0), (600, 14.0)])
        self.assertAlmostEqual(r["limite"], 533.333, places=2)
        self.assertIsNone(analyse.interpoler_limite([(1, 2), (2, 3)])["limite"])
        self.assertEqual(analyse.interpoler_limite([(1, 2), (2, math.inf)])["limite"], 1)

    def test_pannes_reunies(self):
        r1 = {"paliers": [{"clients": 170, "pannes": {"nombre": 2}}]}
        r2 = {"paliers": [{"clients": 170, "pannes": {"nombre": 1}}]}
        self.assertTrue(analyse.pannes_reunies([r1, r2])["tenu"])  # 3 sur 340 : 0,88 %
        self.assertFalse(analyse.pannes_reunies([r1])["tenu"])     # 2 sur 170 : 1,2 %


if __name__ == "__main__":
    unittest.main()


__all__ = ["collections"]
