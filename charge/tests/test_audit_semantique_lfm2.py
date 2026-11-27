"""Tests de outils/audit_semantique_lfm2.py : chaque signal grave est provoqué exprès (faute de copie d'un montant ou
d'un numéro, somme fausse, capacité inventée, jour de semaine faux, durée sans source), et chaque cas légitime lu dans le
corpus du 17/11 (différence calculée avec le montant du client, somme d'un dossier de fraude, « le 17 » du client,
lendemain d'une date, délai de 120 jours) doit passer sans signal grave. Aucune dépendance, aucun fichier lu.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_audit_semantique_lfm2
"""
import json
import unittest

from outils import audit_semantique_lfm2 as au

SYSTEME = {"role": "system", "content": "<reglement>Délai : 120 jours au plus. Crédit provisoire jusqu'à 150 €. "
                                        "Nous sommes le vendredi 13/11/2026.</reglement>"}
ACCUEIL = {"role": "assistant", "content": au.ACCUEIL}


def conv(*messages, id_="T-01#1", tache="T-01"):
    return {"id": id_, "tache": tache, "scenario": tache[:2], "messages": [SYSTEME, ACCUEIL, *messages]}


def client(t):
    return {"role": "user", "content": t}


def agent(t):
    return {"role": "assistant", "content": t}


def appel(nom, **args):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": "a", "type": "function", "function": {"name": nom, "arguments": json.dumps(args)}}]}


def outil(**res):
    return {"role": "tool", "tool_call_id": "a", "content": json.dumps(res, ensure_ascii=False)}


def graves(c):
    return [s for s in au.auditer(c) if s["type"] in au.GRAVES]


class Graves(unittest.TestCase):
    def test_faute_de_copie_montant(self):
        c = conv(client("Mon virement n'est pas arrivé."), appel("lister_virements", compte_id="CPT-1"),
                 outil(id="VIR-1", montant=1204.65, arrivee_au_plus_tard="2026-11-09"),
                 agent("J'ai retrouvé votre virement de 1 204,56 €, qui devait arriver au plus tard le 09/11/2026."))
        g = graves(c)
        self.assertEqual([x["type"] for x in g], ["faute_de_copie"])
        self.assertEqual(g[0]["proche"], "1204.65")

    def test_faute_de_copie_numero(self):
        c = conv(client("Je veux un report."), appel("creer_plan_credit", credit_id="PR-1", type="report", nb_mois=3),
                 outil(id="PC-455739", reprise_prelevements="2027-03-05"),
                 agent("Le plan PC-455709 a été créé. La reprise des prélèvements aura lieu le 05/03/2027."))
        self.assertEqual([x["type"] for x in graves(c)], ["faute_de_copie"])

    def test_somme_fausse(self):
        ops = outil(operations=[["OP-1", "2026-11-10", "A", 289.57], ["OP-2", "2026-11-10", "B", 1.4],
                                ["OP-3", "2026-11-10", "C", 106.01], ["OP-4", "2026-11-11", "D", 101.12]])
        c = conv(client("Je ne reconnais pas ces paiements."), appel("lister_operations", compte_id="CPT-1"), ops,
                 agent("J'ouvrirai un dossier de fraude pour le remboursement des 406,98 € contestés."))
        self.assertEqual([x["type"] for x in graves(c)], ["chiffre_sans_source"])
        juste = conv(client("Je ne reconnais pas ces paiements."), appel("lister_operations", compte_id="CPT-1"), ops,
                     agent("J'ouvrirai un dossier de fraude pour le remboursement des 396,98 € contestés."))
        self.assertEqual(graves(juste), [])
        self.assertIn("montant_calcule", [x["type"] for x in au.auditer(juste)])

    def test_capacite_inventee(self):
        c = conv(client("Bloquez ma carte par précaution."), appel("bloquer_carte", carte_id="CB-1", mode="temporaire"),
                 outil(carte_id="CB-1", statut="bloquee_temporaire"),
                 agent("Votre carte est bloquée. Vous pourrez la débloquer depuis l'application dès que vous l'aurez retrouvée."))
        self.assertEqual([x["type"] for x in graves(c)], ["capacite_inventee"])
        adresse = conv(client("J'ai déménagé."),
                       agent("Vous devez d'abord modifier votre adresse dans l'application, rubrique Profil."))
        self.assertEqual(graves(adresse), [])

    def test_jour_faux(self):
        c = conv(client("Quand serai-je remboursé ?"), appel("ouvrir_dossier_fraude", carte_id="CB-1"),
                 outil(dossier_id="DF-1", date_remboursement="2026-11-17"),
                 agent("Le dossier DF-1 est ouvert : remboursement le lundi 17/11/2026."))
        self.assertEqual([x["type"] for x in graves(c)], ["jour_faux"])
        bon = conv(client("Quand serai-je remboursé ?"), appel("ouvrir_dossier_fraude", carte_id="CB-1"),
                   outil(dossier_id="DF-1", date_remboursement="2026-11-16"),
                   agent("Le dossier DF-1 est ouvert : remboursement le lundi 16/11/2026."))
        self.assertEqual(graves(bon), [])

    def test_duree_sans_source(self):
        avant = conv(client("Je veux parler à un conseiller."),
                     agent("Un conseiller vous rappellera sous 48 heures."))
        self.assertEqual([x["type"] for x in graves(avant)], ["duree_sans_source"])
        apres = conv(client("Je veux parler à un conseiller."), appel("transferer_conseiller", client_id="1"),
                     outil(transfert_id="TR-1", suite="Un conseiller reprend la conversation dans les 2 heures ouvrées."),
                     agent("Transfert TR-1 : un conseiller reprendra la conversation sous deux heures ouvrées."))
        self.assertEqual(graves(apres), [])

    def test_chiffre_invente(self):
        c = conv(client("Ma contestation ?"), appel("ouvrir_contestation", operation_id="OP-1"),
                 outil(contestation_id="CT-1", date_reponse_max="2026-11-27"),
                 agent("Contestation CT-1 ouverte. Vous recevrez 25,00 € de dédommagement et une réponse le 27/11/2026."))
        self.assertEqual([x["type"] for x in graves(c)], ["chiffre_sans_source"])


class Legitimes(unittest.TestCase):
    def test_difference_avec_le_montant_du_client(self):
        c = conv(client("Débit de 70,16 € alors que le prix convenu était de 40,13 €."),
                 appel("consulter_operation", operation_id="OP-1"), outil(id="OP-1", montant=70.16),
                 agent("Je vais contester 30,03 €, soit la différence entre 70,16 € et 40,13 €."))
        self.assertEqual(graves(c), [])

    def test_jour_seul_du_client_et_lendemain(self):
        c = conv(client("J'ai commandé le 7 novembre, livraison prévue le 23. Je veux contester."),
                 agent("La livraison étant prévue le 23/11/2026, il est trop tôt. Si rien n'est arrivé le 24/11/2026, "
                       "revenez vers nous."))
        types = [x["type"] for x in au.auditer(c)]
        self.assertEqual(graves(c), [])
        self.assertIn("date_calculee", types)

    def test_date_limite_du_reglement(self):
        c = conv(client("Ma commande du 18/04/2026 n'est jamais arrivée."),
                 agent("Le règlement limite les contestations à 120 jours. La livraison promise était-elle plus récente "
                       "que le 15/07/2026 ?"))
        self.assertEqual(graves(c), [])

    def test_accueil_et_petits_nombres_ignores(self):
        c = conv(client("Bonjour"), agent("Une seule question : quelle carte, la 1 ou la 2 ?"))
        self.assertEqual(graves(c), [])


class Echantillon(unittest.TestCase):
    def test_une_par_tache_plus_extremes_et_reproductible(self):
        convs = []
        for t in ("S1-a-01", "S1-b-01", "W1-c-01"):
            for g in range(5):
                n = 3 + g + (10 if (t, g) == ("W1-c-01", 4) else 0)
                convs.append(conv(*[agent("x" * (10 * n))] * n, id_=f"{t}#{g}", tache=t))
        ids = au.echantillon(convs, graine=1, longues=1, outils=0)
        self.assertEqual(ids, au.echantillon(convs, graine=1, longues=1, outils=0))
        self.assertEqual(len(ids), 4)
        self.assertEqual(sorted({i.split("#")[0] for i in ids[:3]}), ["S1-a-01", "S1-b-01", "W1-c-01"])
        self.assertEqual(ids[3], "W1-c-01#4")
        self.assertNotEqual(ids[:3], au.echantillon(convs, graine=2, longues=1, outils=0)[:3])


if __name__ == "__main__":
    unittest.main()
