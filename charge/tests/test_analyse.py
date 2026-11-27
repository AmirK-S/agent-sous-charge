"""Les règles de validation ajoutées après la relecture de Fable du protocole v7 (I4) : « file < lot » et « cache au-delà
du préfixe = 0 » dans les conditions d'un palier, la limite interpolée seulement depuis un palier validé, les
tolérances de dérive écrites, le pass^4 au calme.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_analyse
"""
import json
import math
import unittest

from charge import analyse
from charge.calme import pass_k
from charge.tests.test_noyau import journal_synthetique


def retoucher(chemin, f):
    L = [json.loads(l) for l in open(chemin)]
    L = [f(l) for l in L]
    with open(chemin, "w") as fo:
        for l in L:
            fo.write(json.dumps(l) + "\n")
    return chemin


def palier(chemin):
    return analyse.analyser(chemin)["paliers"][0]


class TestFileEtLot(unittest.TestCase):
    def test_file_plus_longue_que_le_lot_invalide_le_palier(self):
        def f(l):
            if l["type"] == "sonde" and l["src"] == "vllm":
                l.update(running=4, waiting=6)
            return l
        p = palier(retoucher(journal_synthetique(), f))
        self.assertFalse(p["conditions"]["file_lot"])
        self.assertEqual(p["file_lot"], {"file_moyenne": 6.0, "lot_moyen": 4.0})
        self.assertFalse(p["valide"])

    def test_file_courte_tient(self):
        def f(l):
            if l["type"] == "sonde" and l["src"] == "vllm":
                l.update(running=10, waiting=1)
            return l
        self.assertTrue(palier(retoucher(journal_synthetique(), f))["conditions"]["file_lot"])


class TestCacheAuDelaDuPrefixe(unittest.TestCase):
    def premier_appel(self, valeur):
        def f(l):
            if l["type"] == "appel" and l["tour"] == 0 and l["rang"] == 0 and l["conv"] == "c3":
                l["tokens_cache"] = valeur
            return l
        return palier(retoucher(journal_synthetique(), f))

    def test_un_client_servi_au_dela_invalide(self):
        p = self.premier_appel(600 + analyse.TOLERANCE_PREFIXE_TOKENS + 1)
        self.assertGreater(p["cache"]["part_au_dela_du_prefixe"], 0)
        self.assertFalse(p["conditions"]["cache_au_dela"])

    def test_tolerance_d_un_bloc(self):
        p = self.premier_appel(600 + analyse.TOLERANCE_PREFIXE_TOKENS)
        self.assertEqual(p["cache"]["part_au_dela_du_prefixe"], 0.0)
        self.assertTrue(p["conditions"]["cache_au_dela"])


class TestDerive(unittest.TestCase):
    def test_tolerances_ecrites(self):
        self.assertEqual(analyse.SEUILS["derive_max"], 0.20)
        self.assertEqual(analyse.PLANCHERS, {"tour_p95_s": 0.5, "attente": 1.0, "kv": 0.02, "age_attente_s": 0.25})

    def test_limite_de_la_tolerance_du_tour_p95(self):
        # première moitié : p95 1,9 s ; borne max(1,9 × 1,2, 1,9 + 0,5) = 2,4 s
        self.assertTrue(palier(journal_synthetique(durees_moitie_2=1.25))["derive"]["tour_p95_s"]["tenu"])   # 2,375 s
        self.assertFalse(palier(journal_synthetique(durees_moitie_2=1.30))["derive"]["tour_p95_s"]["tenu"])  # 2,47 s


class TestLimiteValidee(unittest.TestCase):
    def p(self, d, v, ok):
        return {"debit_h": d, "p95": v, "valide": ok}

    def test_interpolation_depuis_le_plus_haut_valide(self):
        r = analyse.limite_validee([self.p(1000, 6.0, True), self.p(1200, 8.0, True), self.p(1400, 12.0, False)])
        self.assertEqual(r["limite"], 1300.0)

    def test_un_palier_sous_10_s_mais_rejete_ne_sert_pas_de_borne(self):
        # 1 200 tient le délai (9,5 s) mais est rejeté (dérive) : la borne basse est 1 000, pas 1 200
        r = analyse.limite_validee([self.p(1000, 6.0, True), self.p(1200, 9.5, False), self.p(1400, 12.0, False)])
        self.assertEqual((r["limite"], r["encadrement"]), (1000, [1000, 1200]))
        self.assertIn("sans franchir de seuil chiffré", r["methode"])
        # l'ancienne règle aurait interpolé entre 1 200 et 1 400
        self.assertGreater(analyse.interpoler_limite([(1000, 6.0), (1200, 9.5), (1400, 12.0)])["limite"], 1200)

    def test_tous_valides_au_moins(self):
        r = analyse.limite_validee([self.p(1000, 6.0, True), self.p(1200, 8.0, True)])
        self.assertEqual((r["limite"], r["methode"]), (1200, "au moins le dernier palier validé"))

    def test_aucun_valide(self):
        self.assertIsNone(analyse.limite_validee([self.p(1000, 11.0, False)])["limite"])

    def test_infini_au_dessus(self):
        r = analyse.limite_validee([self.p(1000, 6.0, True), self.p(1200, math.inf, False)])
        self.assertEqual(r["limite"], 1000)


class TestChiffreSurChaqueCondition(unittest.TestCase):
    """§ 6 corrigé le 10/11 : chaque condition chiffrée interpolée jusqu'à son seuil ; le plus petit franchissement."""
    def p(self, d, p95, ttft, ok):
        return {"debit_h": d, "p95": p95, "ttft_p99": ttft, "valide": ok}

    def test_repérage_d_avant_gel_10_798(self):
        # 177 et 197/min du 10/11 : le tour p95 franchit 10 s à 183,7/min (11 021), le premier token p99 2 s à 180,0/min
        r = analyse.limite_validee([self.p(177 * 60, 6.364, 1.269, True), self.p(197 * 60, 17.244, 6.191, False)])
        self.assertEqual(round(r["limite"]), 10798)
        self.assertEqual(r["condition"], "premier token p99")
        self.assertEqual(round(r["franchissements"]["tour p95"]), 11021)

    def test_le_tour_p95_seul_quand_le_premier_token_tient(self):
        r = analyse.limite_validee([self.p(1000, 6.0, 1.0, True), self.p(1400, 12.0, 1.5, False)])
        self.assertEqual((r["limite"], r["condition"]), (1266.667, "tour p95"))

    def test_le_premier_token_seul_franchit(self):
        # MTP seul du 10/11 : 171/min rejeté au premier token (2,12 s) sans que le tour p95 franchisse 10 s
        r = analyse.limite_validee([self.p(154 * 60, 5.487, 0.997, True), self.p(171 * 60, 8.489, 2.121, False)])
        self.assertEqual(round(r["limite"]), 10150)

    def test_premier_token_infini_au_dessus_la_borne_basse(self):
        r = analyse.limite_validee([self.p(1000, 6.0, 1.0, True), self.p(1400, 8.0, math.inf, False)])
        self.assertEqual(r["limite"], 1000)

    def test_condition_non_chiffree_la_borne_basse(self):
        r = analyse.limite_validee([self.p(1000, 6.0, 1.0, True), self.p(1400, 8.0, 1.5, False)])
        self.assertEqual(r["limite"], 1000)
        self.assertIn("sans franchir", r["methode"])

    def test_sans_premier_token_comme_avant(self):
        r = analyse.limite_validee([{"debit_h": 1000, "p95": 6.0, "valide": True}, {"debit_h": 1200, "p95": 14.0, "valide": False}])
        self.assertEqual(r["limite"], 1100.0)


class TestCarteSaine(unittest.TestCase):
    """§ 7.5 corrigé le 10/11 : les ralentissements matériels ou thermiques et 87 °C, pas la baisse de fréquence."""
    def carte(self, bridage="0x0000000000000000", temperature=60, frequence_fenetre=1980):
        def f(l):
            if l["type"] == "sonde" and l["src"] == "carte":
                l.update(bridage=bridage, temperature_c=temperature)
                if l["t"] >= 100:
                    l["frequence_sm_mhz"] = frequence_fenetre
            return l
        return palier(retoucher(journal_synthetique(), f))

    def test_la_baisse_sous_le_plafond_de_puissance_ne_rejette_pas(self):
        p = self.carte(bridage="0x0000000000000004", frequence_fenetre=1850)   # SW power cap, −6,6 %
        self.assertTrue(p["conditions"]["carte_saine"])
        self.assertAlmostEqual(p["carte"]["baisse_frequence"], 0.0657, places=3)

    def test_un_ralentissement_materiel_rejette(self):
        p = self.carte(bridage="0x0000000000000008")
        self.assertFalse(p["conditions"]["carte_saine"])
        self.assertIn("HW slowdown", p["carte"]["ralentissements"])

    def test_un_ralentissement_thermique_rejette(self):
        for b in ("0x0000000000000020", "0x0000000000000040"):
            self.assertFalse(self.carte(bridage=b)["conditions"]["carte_saine"])

    def test_la_temperature_rejette_a_87(self):
        self.assertTrue(self.carte(temperature=86)["conditions"]["carte_saine"])
        self.assertFalse(self.carte(temperature=87)["conditions"]["carte_saine"])

    def test_masque_illisible_sans_effet(self):
        self.assertTrue(self.carte(bridage="[N/A]")["conditions"]["carte_saine"])


class TestRobotsALHeure(unittest.TestCase):
    """§ 7.10 révisé (10/11) : sur les premiers tours arrivés dans la fenêtre, (a) part en retard ≤ 1 %, (b) retard
    maximal ≤ 20 s, (c) somme des retards ≤ 1 % du temps des conversations de la fenêtre. Chaque seuil isolé en
    relâchant les deux autres."""
    def retard(self, valeur, seuils=None, numeros=(3,), entete=None):
        def f(l):
            if l["type"] == "tour" and l["numero"] in numeros and l["tour"] == 0:
                l["retard_robot"] = valeur
            if l["type"] == "seance" and entete:
                l["config"].update(entete)
            return l
        return analyse.analyser(retoucher(journal_synthetique(), f), {**analyse.SEUILS, **(seuils or {})})["paliers"][0]

    def test_a_la_part(self):
        self.assertFalse(self.retard(0.1)["conditions"]["robots_a_l_heure"])                        # 1/20 = 5 %
        self.assertTrue(self.retard(0.1, {"robot_retard_part_max": 0.05})["conditions"]["robots_a_l_heure"])

    def test_b_le_retard_maximal(self):
        lache = {"robot_retard_part_max": 1.0, "robot_retard_effet_max": 1.0}
        self.assertFalse(self.retard(20.5, lache)["conditions"]["robots_a_l_heure"])
        self.assertTrue(self.retard(19.5, lache)["conditions"]["robots_a_l_heure"])

    def test_c_l_effet_sur_le_debit_offert(self):
        lache = {"robot_retard_part_max": 1.0, "robot_retard_max_s": 100.0}
        p = self.retard(9.0, lache)   # 9 s sur environ 600 s de conversations : 1,5 %
        r = p["generateur"]["robots_a_l_heure"]
        self.assertGreater(r["effet"], 0.01)
        self.assertFalse(p["conditions"]["robots_a_l_heure"])
        self.assertTrue(self.retard(9.0, {**lache, "robot_retard_effet_max": r["effet"] + 1e-4})["conditions"]["robots_a_l_heure"])

    def test_le_rapport(self):
        r = self.retard(2.04, numeros=(3, 4))["generateur"]["robots_a_l_heure"]
        self.assertEqual((r["premiers_tours"], r["en_retard"], r["part"], r["max_s"], r["somme_s"]), (20, 2, 0.1, 2.04, 4.08))
        self.assertIsNotNone(r["effet"])

    def test_seuls_les_premiers_tours_comptent(self):
        def f(l):
            if l["type"] == "tour" and l["tour"] == 1:
                l["retard_robot"] = 30.0
            return l
        self.assertTrue(palier(retoucher(journal_synthetique(), f))["conditions"]["robots_a_l_heure"])

    def test_sans_objet_en_rejeu(self):
        p = self.retard(25.0, entete={"rejeu": "enregistrement.jsonl"})
        self.assertTrue(p["conditions"]["robots_a_l_heure"])
        self.assertTrue(p["generateur"]["robots_a_l_heure"]["sans_objet_rejeu"])

    def test_le_palier_se_rejoue_pour_l_instrument(self):
        import os, tempfile
        from charge import marches_outils
        c = {k: True for k in self.retard(3)["conditions"]}
        c["robots_a_l_heure"] = False
        p = {"valide": False, "a_rejouer": False, "conditions": c}
        with tempfile.TemporaryDirectory() as d:
            json.dump({"paliers": [p]}, open(os.path.join(d, "rapport.json"), "w"))
            self.assertEqual(marches_outils.palier_etat(d), "instrument")
            c["tour_p95"] = False   # rejeté aussi par le système : pas un rejeu
            json.dump({"paliers": [p]}, open(os.path.join(d, "rapport.json"), "w"))
            self.assertEqual(marches_outils.palier_etat(d), "rejete")

    def test_a_l_heure(self):
        self.assertTrue(palier(journal_synthetique())["conditions"]["robots_a_l_heure"])


class TestPassK(unittest.TestCase):
    def test_pass_4(self):
        convs = []
        n = 0
        for tache, resultats in (("a", [1, 1, 1, 1]), ("b", [1, 0, 1, 1]), ("c", [1, 1])):
            for ok in resultats:
                convs.append({"numero": n, "tache": tache, "resultat": "finie", "reussie": bool(ok)})
                n += 1
        r = pass_k(convs, 4)
        self.assertEqual((r["taches"], r["pass_k"], r["reussite_moyenne"]), (2, 0.5, 0.875))   # « c » joué 2 fois : écarté


if __name__ == "__main__":
    unittest.main()
