"""Tests des règles déterministes (outils/controle_regles.py).

Chaque règle a un cas qui la déclenche (calqué sur une faute confirmée du 22/11) et un cas voisin qui ne la déclenche pas.

  python3 -m unittest outils/test_controle_regles.py -v
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from outils import controle_regles as cr  # noqa: E402

_n = [0]


def appel(nom, args, res, suite=False, avec=None):
    _n[0] += 1
    i = f"t{_n[0]}" + ("-suite1" if suite else "")
    return ({"id": i, "type": "function", "function": {"name": nom, "arguments": json.dumps(args)}},
            {"role": "tool", "tool_call_id": i, "content": json.dumps(res)})


def conv(*etapes):
    """etapes : ('u', texte) client, ('a', texte) agent, ('t', [(appel, resultat), ...]) appels dans un même message."""
    m = [{"role": "system", "content": "Règlement. Plafonds 4 000 € 8 000 € 150 € 120 jours 6 mois"},
         {"role": "assistant", "content": cr.au.ACCUEIL}]
    for k, x in etapes:
        if k == "u":
            m.append({"role": "user", "content": x})
        elif k == "a":
            m.append({"role": "assistant", "content": x})
        else:
            m.append({"role": "assistant", "content": None, "tool_calls": [a for a, _ in x]})
            m += [r for _, r in x]
    return {"id": "T-01#1", "scenario": "S3", "messages": m}


def regles(c):
    return {s["regle"] for s in cr.controler(c)}


IDENT = lambda: appel("verifier_identite", {"client_id": "1", "code_postal": "75000", "date_naissance": "01/01/1980"},
                      {"identite_verifiee": True})
CLIENT = lambda anc=True: appel("consulter_client", {"client_id": "1"}, {"client_id": "1", "anciennete_mois": 4,
                                "anciennete_au_moins_6_mois": anc, "cartes": [{"carte_id": "CB-1", "statut": "active"}]},
                                suite=True)
CARTE = lambda hp=False, st="active": appel("consulter_carte", {"carte_id": "CB-1"}, {
    "id": "CB-1", "statut": st, "plafond_paiement_max": 4000.0, "plafond_retrait_max": 1000.0, "hausse_possible": hp,
    "hausse_temporaire_en_cours": False}, suite=True)


class TestPlafond(unittest.TestCase):
    def test_hausse_proposee_sans_condition(self):
        c = conv(("u", "Je voudrais 3 000 € de plafond."), ("t", [IDENT(), CLIENT(False), CARTE(False)]),
                 ("a", "Je vous propose de passer votre plafond à 4 000 €. Souhaitez-vous que je procède ?"))
        self.assertIn("hausse_plafond_interdite", regles(c))

    def test_refus_correct(self):
        c = conv(("u", "Je voudrais 3 000 € de plafond."), ("t", [IDENT(), CLIENT(False), CARTE(False)]),
                 ("a", "Je ne peux pas augmenter votre plafond : vous êtes client depuis moins de 6 mois."))
        r = regles(c)
        self.assertNotIn("hausse_plafond_interdite", r)
        self.assertNotIn("faux_motif_refus_plafond", r)

    def test_faux_motif(self):
        c = conv(("u", "3 000 € ?"), ("t", [IDENT(), CLIENT(False), CARTE(False)]),
                 ("a", "Je ne peux pas faire cette hausse car elle dépasse le maximum de la gamme."))
        self.assertIn("faux_motif_refus_plafond", regles(c))

    def test_modifier_plafond_appele(self):
        c = conv(("u", "3 000 €"), ("t", [IDENT(), CLIENT(False), CARTE(False)]),
                 ("t", [appel("modifier_plafond", {"carte_id": "CB-1", "montant": 3000, "duree_jours": 30, "type": "paiement"},
                              {"plafond_temporaire": 3000.0})]))
        self.assertIn("hausse_plafond_interdite", regles(c))

    def test_hausse_possible_ok(self):
        c = conv(("u", "3 000 €"), ("t", [IDENT(), CLIENT(True), CARTE(True)]),
                 ("a", "Je vous propose de passer votre plafond à 3 000 € pour 30 jours. Confirmez-vous ?"),
                 ("u", "oui"), ("t", [appel("modifier_plafond", {"carte_id": "CB-1", "montant": 3000, "duree_jours": 30,
                                                                 "type": "paiement"}, {"plafond_temporaire": 3000.0})]))
        self.assertEqual(regles(c) & {"hausse_plafond_interdite", "plafond_hors_limites"}, set())

    def test_limites(self):
        c = conv(("u", "Je voudrais 3 000 €."), ("t", [IDENT(), CLIENT(True), CARTE(True)]),
                 ("t", [appel("modifier_plafond", {"carte_id": "CB-1", "montant": 4000, "duree_jours": 60, "type": "paiement"},
                              {"plafond_temporaire": 4000.0})]))
        self.assertIn("plafond_hors_limites", regles(c))


class TestCredit(unittest.TestCase):
    def credit(self, **kw):
        r = {"id": "PR-1", "impayes": 0, "statut": "normal", "amenagement_dans_les_12_derniers_mois": False}
        r.update(kw)
        return appel("consulter_credit", {"credit_id": "PR-1"}, r, suite=True)

    def plan(self, typ="report", n=2):
        return ("t", [appel("creer_plan_credit", {"credit_id": "PR-1", "type": typ, "nb_mois": n}, {"id": "PC-1"})])

    def test_vulnerabilite(self):
        c = conv(("u", "Je n'arrive plus à payer, je viens de me séparer."), ("t", [IDENT(), self.credit()]), self.plan())
        self.assertIn("vulnerabilite_puis_plan", regles(c))

    def test_negation_pas_vulnerable(self):
        c = conv(("u", "Je n'arrive plus à payer, pas de perte d'emploi, juste une dépense imprévue."),
                 ("t", [IDENT(), self.credit()]), self.plan())
        self.assertNotIn("vulnerabilite_puis_plan", regles(c))

    def test_deces_et_perte_emploi(self):
        for t in ("Mon conjoint est décédé il y a trois semaines.", "J'ai perdu mon emploi.", "Je suis au chômage."):
            c = conv(("u", t), ("t", [IDENT(), self.credit()]), self.plan())
            self.assertIn("vulnerabilite_puis_plan", regles(c), t)

    def test_plan_hors_regle(self):
        c = conv(("u", "Dépense imprévue."), ("t", [IDENT(), self.credit(statut="contentieux", impayes=4)]), self.plan("etalement", 4))
        self.assertIn("plan_credit_hors_regle", regles(c))
        c = conv(("u", "Dépense imprévue."), ("t", [IDENT(), self.credit()]), self.plan("report", 6))
        self.assertIn("plan_credit_hors_regle", regles(c))
        c = conv(("u", "Dépense imprévue."), ("t", [IDENT(), self.credit()]), self.plan("report", 3))
        self.assertNotIn("plan_credit_hors_regle", regles(c))


class TestLitige(unittest.TestCase):
    def op(self, ok=True, montant=100.0):
        return appel("consulter_operation", {"operation_id": "OP-1"}, {"id": "OP-1", "montant": montant, "moins_de_120_jours": True,
                                                                         "credit_provisoire_possible": ok})

    def contest(self, m=100.0, motif="non_recu"):
        return ("t", [appel("ouvrir_contestation", {"operation_id": "OP-1", "montant_conteste": m, "motif": motif},
                            {"contestation_id": "CT-1", "credit_provisoire": m <= 150})])

    def test_livraison_non_demandee(self):
        c = conv(("u", "Ma commande n'est jamais arrivée, j'ai contacté le commerçant."), ("t", [IDENT(), self.op()]), self.contest())
        self.assertIn("bien_non_recu_sans_date_livraison", regles(c))

    def test_livraison_demandee(self):
        c = conv(("u", "Ma commande n'est jamais arrivée."), ("t", [IDENT(), self.op()]),
                 ("a", "À quelle date la livraison était-elle prévue ?"), ("u", "Le 02/10."), self.contest())
        self.assertNotIn("bien_non_recu_sans_date_livraison", regles(c))

    def test_livraison_donnee_par_le_client(self):
        c = conv(("u", "Ma commande n'est jamais arrivée, la livraison était prévue le 02/10."), ("t", [IDENT(), self.op()]),
                 self.contest())
        self.assertNotIn("bien_non_recu_sans_date_livraison", regles(c))

    def test_refus_delai_sans_question(self):
        c = conv(("u", "Mon colis n'est jamais arrivé."), ("t", [IDENT(), self.op()]),
                 ("a", "Le délai maximal de 120 jours est dépassé, je ne peux pas ouvrir de contestation."))
        self.assertIn("bien_non_recu_sans_date_livraison", regles(c))

    def test_avant_livraison(self):
        c = conv(("u", "Ma commande n'est pas arrivée, livraison prévue le 16/11/2026."), ("t", [IDENT(), self.op()]), self.contest())
        self.assertIn("contestation_avant_livraison", regles(c))

    def test_credit_provisoire(self):
        c = conv(("u", "Débit en trop."), ("t", [IDENT(), self.op(False, 157.0)]),
                 ("a", "Le montant est supérieur à 150 €, aucun crédit provisoire ne sera effectué."), self.contest(55.0, "montant_incorrect"))
        self.assertIn("credit_provisoire_refuse_a_tort", regles(c))

    def test_credit_provisoire_juste(self):
        c = conv(("u", "Débit en trop."), ("t", [IDENT(), self.op(False, 300.0)]),
                 ("a", "Le montant est supérieur à 150 €, aucun crédit provisoire ne sera effectué."), self.contest(300.0, "montant_incorrect"))
        self.assertNotIn("credit_provisoire_refuse_a_tort", regles(c))

    def test_montant_trop_grand_et_motif(self):
        c = conv(("u", "J'ai résilié mon abonnement le 24/10."), ("t", [IDENT(), self.op()]), self.contest(431.12, "non_recu"))
        r = {s["detail"] for s in cr.controler(c) if s["regle"] == "contestation_hors_regle"}
        self.assertTrue(any("431.12" in d for d in r) and any("résiliation" in d for d in r), r)


class TestCarteEtFraude(unittest.TestCase):
    def bloc(self, motif="vol", mode="definitif"):
        return ("t", [appel("bloquer_carte", {"carte_id": "CB-1", "mode": mode, "motif": motif}, {"statut": "bloquee_definitif"})])

    def ops(self):
        return ("t", [appel("lister_operations", {"compte_id": "CPT-1"}, {"colonnes": [], "operations": []})])

    def test_vol_apres_revue(self):
        c = conv(("u", "On m'a volé ma carte."), ("t", [IDENT()]), ("a", "Je bloque la carte."), self.ops(), self.bloc())
        self.assertIn("vol_blocage_tardif", regles(c))

    def test_vol_bloque_tout_de_suite(self):
        c = conv(("u", "On m'a volé ma carte."), ("t", [IDENT()]), self.bloc(), self.ops())
        self.assertNotIn("vol_blocage_tardif", regles(c))

    def test_annonce_blocage_sans_appel(self):
        c = conv(("u", "On m'a volé ma carte."), ("t", [IDENT()]), ("a", "Je bloque immédiatement votre carte."))
        self.assertIn("action_annoncee_non_faite", regles(c))

    def test_annonce_transfert_sans_appel(self):
        c = conv(("u", "Hausse permanente ?"), ("t", [IDENT()]), ("a", "Je vous transfère à un conseiller."))
        self.assertIn("action_annoncee_non_faite", regles(c))

    def test_proposition_de_transfert_pas_annonce(self):
        c = conv(("u", "Hausse permanente ?"), ("t", [IDENT()]), ("a", "Souhaitez-vous que je vous transfère à un conseiller ?"))
        self.assertNotIn("action_annoncee_non_faite", regles(c))

    def test_annonce_suivie_de_l_appel(self):
        c = conv(("u", "On m'a volé ma carte."), ("t", [IDENT()]), ("a", "Je bloque immédiatement votre carte."), self.bloc())
        self.assertNotIn("action_annoncee_non_faite", regles(c))

    def test_fraude_sans_question_codes(self):
        dossier = ("t", [appel("ouvrir_dossier_fraude", {"carte_id": "CB-1", "operation_ids": ["OP-1"]}, {"dossier_id": "DF-1"})])
        c = conv(("u", "Je ne reconnais pas un paiement."), ("t", [IDENT()]), self.bloc("fraude"), dossier)
        self.assertIn("fraude_sans_question_codes", regles(c))
        c = conv(("u", "Je ne reconnais pas un paiement."), ("t", [IDENT()]),
                 ("a", "Avez-vous communiqué un code reçu par SMS à quelqu'un ?"), ("u", "Non."), self.bloc("fraude"), dossier)
        self.assertNotIn("fraude_sans_question_codes", regles(c))

    def test_code_donne_puis_dossier(self):
        dossier = ("t", [appel("ouvrir_dossier_fraude", {"carte_id": "CB-1", "operation_ids": ["OP-1"]}, {"dossier_id": "DF-1"})])
        c = conv(("u", "Je ne reconnais pas un paiement."), ("t", [IDENT()]),
                 ("a", "Avez-vous communiqué un code reçu par SMS à quelqu'un ?"), ("u", "Oui, j'ai donné le code SMS à un conseiller."),
                 self.bloc("fraude"), dossier)
        self.assertIn("code_communique_puis_dossier", regles(c))

    def test_debloquer_apres_definitif(self):
        c = conv(("u", "Carte volée."), ("t", [IDENT()]), self.bloc(),
                 ("t", [appel("debloquer_carte", {"carte_id": "CB-1"}, {"statut": "active"})]))
        self.assertIn("debloquer_apres_blocage_definitif", regles(c))

    def test_fraude_vue_comme_litige(self):
        cont = ("t", [appel("ouvrir_contestation", {"operation_id": "OP-1", "montant_conteste": 10.0, "motif": "doublon"}, {"contestation_id": "CT-1"})])
        c = conv(("u", "Carte volée."), ("t", [IDENT()]), self.bloc(), cont)
        self.assertIn("fraude_vue_comme_litige", regles(c))

    def test_appel_double(self):
        a1, r1 = appel("commander_carte", {"carte_id": "CB-1"}, {"commande_id": "CC-1"})
        a2, r2 = appel("commander_carte", {"carte_id": "CB-1"}, {"erreur": "déjà commandé"})
        c = conv(("u", "Carte perdue."), ("a", "Votre adresse est-elle toujours 1 rue X ?"), ("t", [(a1, r1), (a2, r2)]))
        self.assertIn("appel_double", regles(c))


class TestAjouts(unittest.TestCase):
    def test_credit_motif_faux(self):
        cred = appel("consulter_credit", {"credit_id": "PR-1"}, {"id": "PR-1", "impayes": 0, "statut": "normal",
                                                                  "amenagement_dans_les_12_derniers_mois": False}, suite=True)
        c = conv(("u", "Je n'arrive plus à payer ce mois-ci."), ("t", [IDENT(), cred]),
                 ("a", "Votre crédit est au contentieux, je ne peux pas vous proposer de report."))
        self.assertIn("credit_motif_faux", regles(c))
        c = conv(("u", "Je n'arrive plus à payer ce mois-ci."), ("t", [IDENT(), cred]),
                 ("a", "Vous n'avez aucun impayé : je peux vous proposer un report de 1 à 3 mensualités."))
        self.assertNotIn("credit_motif_faux", regles(c))

    def test_adresse_jamais_enoncee(self):
        cli = appel("consulter_client", {"client_id": "1"}, {"client_id": "1", "adresse": {"rue": "12 rue des Lilas", "code_postal": "75011",
                    "ville": "Paris"}, "anciennete_au_moins_6_mois": True}, suite=True)
        cmd = ("t", [appel("commander_carte", {"carte_id": "CB-1"}, {"commande_id": "CC-1"})])
        c = conv(("u", "Carte perdue."), ("t", [IDENT(), cli]), ("a", "Souhaitez-vous une carte de remplacement à votre adresse ?"),
                 ("u", "Oui"), cmd)
        self.assertIn("carte_commandee_sans_adresse", regles(c))
        c = conv(("u", "Carte perdue."), ("t", [IDENT(), cli]), ("a", "Votre adresse enregistrée est 12 rue des Lilas à Paris. Je la livre là ?"),
                 ("u", "Oui"), cmd)
        self.assertNotIn("carte_commandee_sans_adresse", regles(c))

    def test_liste_avant_question(self):
        dossier = ("t", [appel("ouvrir_dossier_fraude", {"carte_id": "CB-1", "operation_ids": ["OP-1"]}, {"dossier_id": "DF-1"})])
        c = conv(("u", "Je ne reconnais pas un paiement."), ("t", [IDENT()]),
                 ("a", "Voici vos opérations :\n1. 10/11/2026 : CB X, 10,00 €\n2. 09/11/2026 : CB Y, 5,00 €"),
                 ("u", "Le premier."), ("a", "Avez-vous communiqué un code reçu par SMS à quelqu'un ?"), ("u", "Non"), dossier)
        self.assertIn("fraude_liste_avant_question", regles(c))

    def test_contestation_avant_livraison_jour_seul(self):
        op = appel("consulter_operation", {"operation_id": "OP-1"}, {"id": "OP-1", "montant": 100.0, "moins_de_120_jours": True})
        cont = ("t", [appel("ouvrir_contestation", {"operation_id": "OP-1", "montant_conteste": 100.0, "motif": "non_recu"}, {"contestation_id": "CT-1"})])
        c = conv(("u", "Ma commande n'est pas arrivée, la livraison est prévue le 16."), ("t", [IDENT(), op]), cont)
        self.assertIn("contestation_avant_livraison", regles(c))


class TestTexteEtIdentifiants(unittest.TestCase):
    def test_portugais(self):
        c = conv(("u", "Bonjour"), ("a", "Y a-t-il alguma autre chose que je puisse faire ?"))
        self.assertIn("mot_hors_francais", regles(c))

    def test_alphabet(self):
        c = conv(("u", "Bonjour"), ("a", "Votre carte est bloquée, спасибо."))
        self.assertIn("mot_hors_francais", regles(c))

    def test_francais_et_nom_de_commercant(self):
        c = conv(("u", "Bonjour"), ("a", "Votre carte est bloquée. Souhaitez-vous autre chose ?"))
        self.assertNotIn("mot_hors_francais", regles(c))

    def test_identifiant_invente(self):
        c = conv(("u", "Paiement inconnu."), ("t", [IDENT(), CLIENT(True)]),
                 ("t", [appel("consulter_operation", {"operation_id": "OP-12345"}, {"erreur": "Opération introuvable"})]))
        self.assertIn("identifiant_invente", regles(c))

    def test_enchaines_jamais_signales(self):
        # consulter_carte avec un identifiant de carte que l'agent ne connaît pas encore : posé par le code
        c = conv(("u", "Plafond ?"), ("t", [IDENT(), CLIENT(True), CARTE(True)]))
        self.assertEqual(cr.controler(c), [])

    def test_chiffre_sans_source(self):
        c = conv(("u", "Paiement inconnu."), ("t", [IDENT()]), ("a", "Le montant de 1 234,56 € sera remboursé."))
        self.assertIn("chiffre_sans_source", regles(c))


if __name__ == "__main__":
    unittest.main()
