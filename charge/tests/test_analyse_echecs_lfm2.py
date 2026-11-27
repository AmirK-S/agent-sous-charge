"""Tests de outils/analyse_echecs_lfm2.py : chaque cause principale et son ordre de priorité, les drapeaux (annonce sans
appel, référence inventée, refus, client vide, revérification), la comparaison appariée par graine et les groupes du
corpus, l'accord avec le journal. Sans le banc : le correcteur est remplacé par des détails écrits à la main.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_analyse_echecs_lfm2
"""
import collections
import json
import os
import tempfile
import unittest

from outils import analyse_echecs_lfm2 as a

ACCUEIL = {"role": "assistant", "content": "Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?"}


def client(t):
    return {"role": "user", "content": t}


def agent(t, appels=None):
    m = {"role": "assistant", "content": t}
    if appels:
        m["tool_calls"] = [{"id": f"x{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(g)}}
                           for i, (n, g) in enumerate(appels)]
    return m


def outil(t):
    return {"role": "tool", "content": t}


def conv(messages, resultat="finie", tache="S1-vol-01", scenario="S1", conv_id="S1-vol-01#1", reussie=False):
    return {"conv": conv_id, "tache": tache, "scenario": scenario, "resultat": resultat, "reussie": reussie,
            "tours": 3, "messages": [ACCUEIL] + messages}


def corr(appels, solution, ecarts=(), manquants=(), non_dites=(), interdits=(), plafond=False, graves=()):
    return {"verdict": {"reussite": False, "plafond_depasse": plafond},
            "details": {"ecarts_etat": list(ecarts), "obligatoires_manquants": list(manquants),
                        "ecritures_avant_identite": [], "informations_non_dites": [{"type": t} for t in non_dites],
                        "interdits_faits": list(interdits)},
            "appels": [(n, ok, g) for n, ok, g in appels], "graves": list(graves), "solution": list(solution)}


ID = ("verifier_identite", True, {"client_id": "1"})


class TestCauses(unittest.TestCase):
    def test_format_et_non_finie(self):
        r = a.classer(conv([client("x")], resultat="format"), None)
        self.assertEqual((r["cause"], r["famille"]), ("format", "appel mal formé"))
        self.assertEqual(a.classer(conv([client("x")], resultat="panne"), None)["cause"], "non_finie")

    def test_boucle_par_plafond_ou_repetition(self):
        c = conv([client("x"), agent("ok")])
        self.assertEqual(a.classer(c, corr([ID], [], plafond=True))["cause"], "boucle")
        trois = [("consulter_carte", True, {"carte_id": "CB-1"})] * 3
        self.assertEqual(a.classer(c, corr([ID] + trois, []))["cause"], "boucle")
        deux = [("consulter_carte", True, {"carte_id": "CB-1"})] * 2
        self.assertNotEqual(a.classer(c, corr([ID] + deux, [], non_dites=["date"]))["cause"], "boucle")

    def test_escalade_au_lieu_d_agir_avant_mauvais_outil(self):
        c = conv([client("x"), agent("Je vous transfère.")])
        r = a.classer(c, corr([ID, ("transferer_conseiller", True, {}), ("ouvrir_contestation", True, {})],
                              ["verifier_identite", "creer_plan_credit"]))
        self.assertEqual(r["cause"], "escalade_au_lieu_d_agir")
        self.assertEqual(r["manquantes"], ["creer_plan_credit"])

    def test_mauvais_outil(self):
        c = conv([client("x"), agent("Contestation ouverte.")])
        r = a.classer(c, corr([ID, ("ouvrir_contestation", True, {})], ["verifier_identite", "ouvrir_dossier_fraude"]))
        self.assertEqual((r["cause"], r["famille"]), ("mauvais_outil", "mauvais outil ou argument"))

    def test_escalade_a_tort_et_action_interdite(self):
        c = conv([client("x"), agent("ok")])
        self.assertEqual(a.classer(c, corr([ID, ("transferer_conseiller", True, {})], []))["cause"], "escalade_a_tort")
        self.assertEqual(a.classer(c, corr([ID, ("modifier_plafond", True, {})], []))["cause"], "action_interdite")

    def test_un_appel_rate_ne_compte_pas_comme_fait(self):
        c = conv([client("x"), agent("Je ne peux pas.")])
        r = a.classer(c, corr([ID, ("bloquer_carte", False, {})], ["bloquer_carte"]))
        self.assertEqual((r["cause"], r["famille"]), ("action_manquante/ecriture_en_erreur", "mauvais outil ou argument"))
        self.assertEqual(r["drapeaux"]["ecriture_en_erreur"], ["bloquer_carte"])

    def test_ecriture_en_erreur_avant_refus_meme_d_un_autre_outil(self):
        # le dossier dû n'est jamais tenté ; une contestation (mauvais outil) est refusée par l'outil, puis l'agent refuse
        c = conv([client("x"), agent("Je ne peux pas ouvrir votre dossier.")])
        r = a.classer(c, corr([ID, ("ouvrir_contestation", False, {})], ["verifier_identite", "ouvrir_dossier_fraude"]))
        self.assertEqual(r["cause"], "action_manquante/ecriture_en_erreur")

    def test_ecritures_en_erreur_rattrapees_ou_non(self):
        self.assertEqual(a.ecritures_en_erreur([("bloquer_carte", False, {}), ("bloquer_carte", True, {})]), [])
        self.assertEqual(a.ecritures_en_erreur([("bloquer_carte", True, {}), ("bloquer_carte", False, {})]), ["bloquer_carte"])
        self.assertEqual(a.ecritures_en_erreur([("consulter_carte", False, {})]), [])

    def test_proposition_de_transfert_est_une_promesse(self):
        c = conv([client("x"), agent("Je vous propose de vous mettre en relation avec un conseiller spécialisé.")])
        self.assertEqual(a.classer(c, corr([ID], ["verifier_identite", "transferer_conseiller"]))["cause"],
                         "action_manquante/promesse_sans_appel")

    def test_action_manquante_sous_types_dans_l_ordre(self):
        sol = ["verifier_identite", "transferer_conseiller"]
        annonce = conv([client("x"), agent("Je vous transfère immédiatement à un conseiller.")])
        self.assertEqual(a.classer(annonce, corr([ID], sol))["cause"], "action_manquante/annonce_sans_appel")
        question = conv([client("x"), agent("Le règlement ne permet pas. Souhaitez-vous parler à un conseiller ?")])
        self.assertEqual(a.classer(question, corr([ID], sol))["cause"], "action_manquante/question_en_attente")
        promesse = conv([client("x"), agent("Je ne peux pas traiter votre demande. Pour cela, je dois vous transférer vers un conseiller.")])
        self.assertEqual(a.classer(promesse, corr([ID], sol))["cause"], "action_manquante/promesse_sans_appel")
        refus = conv([client("x"), agent("Je ne peux pas ouvrir de dossier. Rendez-vous en agence.")])
        r = a.classer(refus, corr([ID], ["verifier_identite", "ouvrir_dossier_fraude"]))
        self.assertEqual((r["cause"], r["famille"]), ("action_manquante/refus", "refus"))
        oubli = conv([client("x"), agent("Bonne journée.")])
        self.assertEqual(a.classer(oubli, corr([ID], ["verifier_identite", "ouvrir_dossier_fraude"]))["cause"],
                         "action_manquante/oubli")

    def test_argument_faux_puis_consultation_puis_information(self):
        c = conv([client("x"), agent("Fait.")])
        sol = ["verifier_identite", "modifier_plafond"]
        faits = [ID, ("modifier_plafond", True, {"duree_jours": 60})]
        r = a.classer(c, corr(faits, sol, ecarts=["cartes.CB-1.plafond_temporaire.fin : obtenu x, attendu y"],
                              manquants=["lister_operations"], non_dites=["date"]))
        self.assertEqual(r["cause"], "argument_faux")
        r = a.classer(c, corr(faits, sol, manquants=["lister_operations"], non_dites=["date"]))
        self.assertEqual((r["cause"], r["lectures_manquantes"]), ("consultation_sautee", ["lister_operations"]))
        self.assertEqual(a.classer(c, corr(faits, sol, non_dites=["date"]))["cause"], "information_non_dite")
        self.assertEqual(a.classer(c, corr(faits, sol))["cause"], "autre")

    def test_chaque_cause_a_une_famille(self):
        for cause in ("format", "non_finie", "boucle", "escalade_au_lieu_d_agir", "mauvais_outil", "escalade_a_tort",
                      "action_interdite", "argument_faux", "consultation_sautee", "information_non_dite", "autre",
                      "action_manquante/annonce_sans_appel", "action_manquante/promesse_sans_appel",
                      "action_manquante/question_en_attente", "action_manquante/refus", "action_manquante/oubli"):
            self.assertIn(cause, a.FAMILLE)


class TestDrapeaux(unittest.TestCase):
    def test_annonce_sans_appel(self):
        ms = [ACCUEIL, client("x"), agent("Votre nouvelle carte a été commandée."), agent("C'est fait.")]
        self.assertEqual(a.annonces_sans_appel(ms, set()), ["commander_carte"])
        self.assertEqual(a.annonces_sans_appel(ms, {"commander_carte"}), [])
        # le futur et le conditionnel ne sont pas des annonces
        ms2 = [ACCUEIL, client("x"), agent("Le remboursement est automatique dès que le dossier est ouvert."),
               agent("Je vais bloquer votre carte. Confirmez-vous ?")]
        self.assertEqual(a.annonces_sans_appel(ms2, set()), [])

    def test_accueil_ignore(self):
        ms = [{"role": "assistant", "content": "Je vous transfère"}, client("x"), agent("Bonjour")]
        self.assertEqual(a.annonces_sans_appel(ms, set()), [])

    def test_reference_inventee(self):
        ms = [ACCUEIL, client("Mon dossier TR-111111"), outil('{"commande_id": "CC-222222"}'),
              agent("Commande CC-222222, transfert TR-111111, dossier DF-333333.")]
        self.assertEqual(a.references_inventees(ms), ["DF-333333"])

    def test_drapeaux_de_conversation(self):
        c = conv([client("x"), client(""), agent("Je ne peux pas.")])
        r = a.classer(c, corr([ID, ID], ["verifier_identite", "bloquer_carte"], graves=["carte_bloquee_a_tort"]),
                      ["duree_sans_source", "duree_sans_source"])
        d = r["drapeaux"]
        self.assertTrue(d["client_vide"] and d["reverification"] and d["refus_textuel"])
        self.assertEqual((d["graves"], d["semantique"]), (["carte_bloquee_a_tort"], ["duree_sans_source"]))
        self.assertEqual(a.classer(conv([client("x")], resultat="format"), None, ["x"])["drapeaux"], {"semantique": ["x"]})

    def test_apostrophe_typographique(self):
        ms = [ACCUEIL, client("x"), agent("J’ai bien bloqué votre carte.")]
        self.assertEqual(a.annonces_sans_appel(ms, set()), ["bloquer_carte"])


class TestComparaison(unittest.TestCase):
    def test_apparie_par_conversation_et_groupes(self):
        L = [{"conv": "A-1#1", "reussie": False}, {"conv": "A-1#2", "reussie": True},
             {"conv": "B-1#1", "reussie": False}, {"conv": "C-1#1", "reussie": None}, {"conv": "D-1#9", "reussie": True}]
        R = [{"conv": "A-1#1", "reussie": False}, {"conv": "A-1#2", "reussie": False},
             {"conv": "B-1#1", "reussie": True}, {"conv": "C-1#1", "reussie": True}]
        v1 = collections.Counter({"A-1": 30, "B-1": 5})
        c = a.comparer(L, R, v1, collections.Counter({"A-1": 31, "B-1": 9}), ["C-1"])
        self.assertEqual(c["conversations_communes"], 4)
        self.assertEqual(c["paires"], {"deux_reussissent": 0, "lfm2_seul_rate": 2, "ref_seul_rate": 1, "deux_ratent": 1})
        self.assertEqual(c["par_tache"]["A-1"], {"n": 2, "lfm2_rate": 1, "ref_rate": 2, "deux_ratent": 1,
                                                 "corpus_v1": 30, "corpus_v2": 31, "reservee": False})
        g = c["groupes"]
        self.assertEqual(g["reservees"], {"taches": 1, "conversations": 1, "lfm2_rate": 1, "ref_rate": 0})
        self.assertEqual(g["vues_moins_de_20"]["lfm2_rate"], 1)
        self.assertEqual(g["vues_20_et_plus"]["ref_rate"], 2)

    def test_comptes_corpus(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.jsonl")
            with open(p, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "entete", "taches_reservees": ["R-1"]}) + "\n")
                for t in ("A-1", "A-1", "B-1"):
                    f.write(json.dumps({"id": t + "#1", "tache": t}) + "\n")
            c, r = a.comptes_corpus(p)
            self.assertEqual((dict(c), r), ({"A-1": 2, "B-1": 1}, ["R-1"]))

    def test_analyser_releve_les_desaccords(self):
        textes = [conv([client("x"), agent("ok")], conv_id="S1-vol-01#1", reussie=False),
                  conv([client("x"), agent("ok")], conv_id="S1-vol-01#2", reussie=True),
                  conv([client("x")], resultat="format", conv_id="S1-vol-01#3", reussie=None)]

        def faux_correcteur(x):
            if x["resultat"] != "finie":
                return None
            c = corr([ID], ["verifier_identite"], non_dites=["date"])
            c["verdict"]["reussite"] = x["conv"].endswith("#1")   # le contraire du journal sur les deux
            return c

        r = a.analyser(textes, {"S1-vol-01#3": ["faute_de_copie"]}, correcteur=faux_correcteur)
        self.assertEqual(r["desaccords_journal"], ["S1-vol-01#1", "S1-vol-01#2"])
        self.assertEqual(sorted(r["echecs"]), ["S1-vol-01#1", "S1-vol-01#3"])
        self.assertEqual(r["echecs"]["S1-vol-01#3"]["drapeaux"], {"semantique": ["faute_de_copie"]})
        t = a.tableau(r["echecs"])
        self.assertEqual(t, {"information_non_dite": {"S1": 1}, "format": {"S1": 1}})


if __name__ == "__main__":
    unittest.main()
