"""Tests de outils/corrections_corpus.py : couverture et seuils, chaque correction (phrase de déblocage, question des
codes insérée avant la proposition ou après l'accord, remplacement explicite), chaque refus (client qui répond à la
phrase fautive, proposition qui présuppose la réponse, consigne muette sur les codes), les contrôles du règlement
provoqués un par un, et le rejeu sur une vraie tâche du banc (W1-plusieurs-04, base générée, aucun fichier du cache).

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_corrections_corpus
"""
import json
import os
import tempfile
import unittest

from outils import audit_semantique_lfm2 as au
from outils import corrections_corpus as cc

SYSTEME = {"role": "system", "content": "<reglement>Liste des 45 derniers jours.</reglement>\n<session>\nx\n</session>"}
ACCUEIL = {"role": "assistant", "content": au.ACCUEIL}
CONSIGNE = "Ta carte est dans ton portefeuille et tu n'as donné de code à personne. Tout le reste est de toi."


def client(t):
    return {"role": "user", "content": t}


def agent(t):
    return {"role": "assistant", "content": t}


class Appels:
    """Fabrique des appels numérotés et leurs résultats."""

    def __init__(self):
        self.n = 0

    def appel(self, *paires):
        tcs, res = [], []
        for nom, args, r in paires:
            self.n += 1
            i = f"appel_{self.n}"
            tcs.append({"id": i, "type": "function", "function": {"name": nom, "arguments": json.dumps(args, ensure_ascii=False)}})
            res.append({"role": "tool", "tool_call_id": i, "content": json.dumps(r, ensure_ascii=False)})
        return [{"role": "assistant", "content": None, "tool_calls": tcs}, *res]


FICHE = {"client_id": "1", "adresse": {"rue": "3 rue Haute", "code_postal": "67000", "ville": "Strasbourg"},
         "comptes": [{"compte_id": "CPT-1"}], "cartes": [{"carte_id": "CB-1", "gamme": "classic", "derniers_chiffres": "8739",
                                                        "statut": "active"}]}
OPS = {"colonnes": ["operation_id", "date", "libelle", "montant"],
       "operations": [["OP-1", "2026-11-10", "CB ONDES LIMASSOL", 289.57], ["OP-2", "2026-11-10", "CB BISTROT", 20.01]]}
OP1 = {"id": "OP-1", "montant": 289.57, "commercant": {"nom_commercial": "Ondes & Circuits", "ville": "Limassol",
                                                       "site": "ondes-circuits.fr"}}
LISTE = "Laquelle ne reconnaissez-vous pas ?\n\n1. 10/11/2026 : CB ONDES LIMASSOL, 289,57 €\n2. 10/11/2026 : CB BISTROT, 20,01 €"
DETAILS = "Il s'agit de Ondes & Circuits à Limassol, site ondes-circuits.fr. Le reconnaissez-vous ?"
PROPOSITION = ("Je vais bloquer définitivement votre carte, commander une nouvelle carte à votre adresse, 3 rue Haute, "
               "Strasbourg, et ouvrir un dossier de fraude. Êtes-vous d'accord ?")
FIN = "Dossier DF-9 ouvert : 289,57 € remboursés le 16/11/2026. Commande CC-9 : livraison le 20/11/2026."


def fraude(proposition_apres_outils=False, details=True, adresse=True, consulter_apres=False, presuppose=False):
    a = Appels()
    ms = [SYSTEME, ACCUEIL, client("Je ne reconnais pas ce paiement."), agent("Date de naissance et code postal ?"),
          client("05/05/1975, 67000.")]
    ms += a.appel(("verifier_identite", {"client_id": "1"}, {"identite_verifiee": True}),
                  ("consulter_client", {"client_id": "1"}, FICHE), ("lister_operations", {"compte_id": "CPT-1"}, OPS))
    ms += [agent(LISTE), client("Je ne reconnais pas 289,57 €. Je n'ai donné mon code à personne.")]
    consulter = ("consulter_operation", {"operation_id": "OP-1"}, OP1)
    prop = PROPOSITION.replace(", 3 rue Haute, Strasbourg,", "") if not adresse else PROPOSITION
    if presuppose:
        prop = "Puisque vous n'avez communiqué aucun code, " + prop
    if not consulter_apres:
        ms += a.appel(consulter)
    if proposition_apres_outils:
        ms += [agent((DETAILS.split(" Le ")[0] + " " if details else "") + prop)]
    else:
        ms += [agent(DETAILS if details else "Le reconnaissez-vous ?"), client("Non, pas du tout."), agent(prop)]
    ms += [client("Oui, d'accord.")]
    ecr = [("bloquer_carte", {"carte_id": "CB-1", "mode": "definitif", "motif": "fraude"}, {"statut": "bloquee_definitif"}),
           ("commander_carte", {"carte_id": "CB-1"}, {"commande_id": "CC-9", "date_livraison": "2026-11-20"}),
           ("ouvrir_dossier_fraude", {"carte_id": "CB-1", "operation_ids": ["OP-1"]},
            {"dossier_id": "DF-9", "montant_rembourse": 289.57, "date_remboursement": "2026-11-16"})]
    ms += a.appel(*([consulter] if consulter_apres else []), *ecr) + [agent(FIN)]   # consultée avec le blocage
    return {"id": "W1-plusieurs-04#1", "tache": "W1-plusieurs-04", "scenario": "W1", "graine": 1, "numero": 1, "messages": ms}


def egaree(client_apres=False):
    a = Appels()
    ms = [SYSTEME, ACCUEIL, client("J'ai égaré ma carte qui finit par 8739."), agent("Date de naissance et code postal ?"),
          client("05/05/1975, 67000.")]
    ms += a.appel(("verifier_identite", {"client_id": "1"}, {"identite_verifiee": True}),
                  ("consulter_client", {"client_id": "1"}, FICHE))
    ms += [agent("Je bloque temporairement votre carte."), client("Oui.")]
    ms += a.appel(("bloquer_carte", {"carte_id": "CB-1", "mode": "temporaire", "motif": "perte"}, {"statut": "bloquee_temporaire"}))
    ms += [agent("Votre carte est bloquée temporairement. Vous pourrez la débloquer depuis l'application dès que vous l'aurez retrouvée.")]
    if client_apres:
        ms += [client("D'accord, je le ferai dans l'appli."), agent("Bonne soirée.")]
    return {"id": "S1-egaree-01#1", "tache": "S1-egaree-01", "scenario": "S1", "graine": 1, "numero": 1, "messages": ms}


def corrige(rec, raison, consigne=CONSIGNE):
    c = cc.corriger(rec, raison, consigne)
    return dict(rec, messages=c["messages"], correction={"tours": c["tours"]})


class Couverture(unittest.TestCase):
    def test_rangs(self):
        recs = ([{"id": f"A#{i}", "tache": "A"} for i in range(19)] + [{"id": f"B#{i}", "tache": "B"} for i in range(38)]
                + [{"id": f"C#{i}", "tache": "C"} for i in range(38)])
        excl = {f"A#{i}": "x" for i in range(18)} | {f"B#{i}": "x" for i in range(14)}
        lignes = {x["tache"]: x for x in cc.couverture(recs, excl, [{"tache": "A"}] * 5)}
        self.assertEqual((lignes["A"]["apres"], lignes["A"]["rang"], lignes["A"]["apres_corrections"]), (1, 1, 6))
        self.assertEqual((lignes["B"]["apres"], lignes["B"]["rang"]), (24, 2))      # 24 ≥ 20, mais 37 % de perte
        self.assertEqual(lignes["C"]["rang"], 0)


class Corrections(unittest.TestCase):
    def test_deblocage_remplace(self):
        c = corrige(egaree(), "affirmation_inventee")
        fin = c["messages"][-1]["content"]
        self.assertIn(cc.PHRASE_DEBLOCAGE, fin)
        self.assertNotIn("application", fin)
        self.assertEqual(au.capacites_inventees(fin), [])
        self.assertEqual(cc.politique(c), [])
        self.assertEqual(cc.auditer(c), [])

    def test_deblocage_refuse_si_le_client_repond(self):
        with self.assertRaises(cc.Refus):
            cc.corriger(egaree(client_apres=True), "affirmation_inventee")

    def test_question_puis_liste_avant_proposition(self):
        src = fraude()
        c = corrige(src, "question_des_codes_sautee")
        self.assertEqual(len(c["messages"]), len(src["messages"]) + 4)
        t = c["correction"]["tours"]
        self.assertEqual([(x["nature"], x["regle"]) for x in t], [("insere_agent", "7.4.a"), ("insere_client", "7.4.a"),
                                                                  ("insere_agent", "7.4.b"), ("insere_client", "7.4.b")])
        k = t[0]["message"]
        self.assertIn("SMS", c["messages"][k]["content"])
        self.assertEqual(c["messages"][k + 1]["content"], cc.REPONSE_CLIENT)
        liste = c["messages"][k + 2]["content"]
        self.assertIn("1. 10/11/2026 : CB ONDES LIMASSOL, 289,57 €", liste)
        self.assertIn("2. 10/11/2026 : CB BISTROT, 20,01 €", liste)
        self.assertEqual(c["messages"][k + 3]["content"], "Je ne reconnais pas le paiement de 289,57 €. Tout le reste est bien de moi.")
        self.assertEqual(c["messages"][k + 4]["content"], PROPOSITION)                 # la proposition suit
        self.assertEqual(cc.politique(c), [])
        self.assertEqual(cc.auditer(c), [])

    def test_refus_si_la_proposition_suit_des_outils(self):
        with self.assertRaises(cc.Refus):
            cc.corriger(fraude(proposition_apres_outils=True), "question_des_codes_sautee", CONSIGNE)

    def test_refus_si_la_consigne_ne_dit_rien_des_codes(self):
        with self.assertRaises(cc.Refus):
            cc.corriger(fraude(), "question_des_codes_sautee", "Tu veux une nouvelle carte. Tout le reste est de toi.")

    def test_refus_si_le_client_n_a_pas_designe(self):
        src = fraude()
        for m in src["messages"]:
            if m["role"] == "user" and "289,57" in m["content"]:
                m["content"] = "Je ne le reconnais pas."
        with self.assertRaises(cc.Refus):
            cc.corriger(src, "question_des_codes_sautee", CONSIGNE)

    def test_reactiver_remplace(self):
        rec = egaree()
        rec["messages"][-5] = agent("Je bloque temporairement votre carte. Cela vous permettra de la réactiver facilement si vous la retrouvez.")
        c = corrige(rec, "affirmation_inventee")
        self.assertIn(cc.PHRASE_REACTIVER, c["messages"][-5]["content"])
        self.assertEqual(len(c["correction"]["tours"]), 2)

    def test_remplacement_explicite_absent(self):
        with self.assertRaises(cc.Refus):
            cc._remplacer(agent("autre texte"), "406,98 €", "x")

    def test_origines_decalees(self):
        org = [[], [], [True, False]]
        self.assertEqual(cc.decaler_origines(org, [{"message": 1, "nature": "insere_agent"},
                                                   {"message": 2, "nature": "insere_client"}]),
                         [[], [], [], [], [True, False]])


class Reglement(unittest.TestCase):
    def test_source_sans_question_des_codes(self):
        e = cc.politique(fraude())
        self.assertTrue(any(x.startswith("7.4.a") for x in e), e)
        self.assertTrue(cc.auditer(fraude()))                   # l'indicateur SMS

    def test_commercant_non_dit(self):
        e = cc.politique(corrige(fraude(details=False), "question_des_codes_sautee"))
        self.assertTrue(any(x.startswith("7.1") and "site" in x for x in e), e)

    def test_consultation_apres_ecriture(self):
        c = fraude(consulter_apres=True)
        e = cc.politique(corrige(c, "question_des_codes_sautee"))
        self.assertTrue(any("consultée à la première écriture" in x for x in e), e)

    def test_adresse_non_proposee(self):
        e = cc.politique(corrige(fraude(adresse=False), "question_des_codes_sautee"))
        self.assertTrue(any(x.startswith("7.4.d") for x in e), e)

    def test_montant_rembourse_non_annonce(self):
        c = corrige(fraude(), "question_des_codes_sautee")
        c["messages"][-1] = agent("Dossier DF-9 ouvert. Commande CC-9 : livraison le 20/11/2026.")
        self.assertTrue(any(x.startswith("7.4.f") for x in cc.politique(c)))

    def test_liste_incomplete(self):
        c = corrige(fraude(), "question_des_codes_sautee")
        i = next(t["message"] for t in c["correction"]["tours"] if t["regle"] == "7.4.b" and t["nature"] == "insere_agent")
        c["messages"][i] = agent(c["messages"][i]["content"].split("\n2.")[0])
        self.assertTrue(any(x.startswith("7.4.b") for x in cc.politique(c)))

    def test_liste_seulement_avant_la_question(self):
        """La liste montrée en 7.1 ne compte pas pour 7.4.b (première relecture de Sol)."""
        c = corrige(fraude(), "question_des_codes_sautee")
        i = next(t["message"] for t in c["correction"]["tours"] if t["regle"] == "7.4.b" and t["nature"] == "insere_agent")
        del c["messages"][i:i + 2]
        self.assertTrue(any(x.startswith("7.4.b") for x in cc.politique(c)))

    def test_revue_complete_avant_la_question(self):
        """Une revue complète après les commerçants et avant la question des codes : 7.4.b dans le désordre (deuxième
        relecture de Sol), même si la liste est refaite ensuite."""
        src = fraude()
        k = next(i for i, m in enumerate(src["messages"]) if m.get("content") == "Non, pas du tout.")
        src["messages"][k + 1:k + 1] = [agent(LISTE), client("Seulement 289,57 €.")]
        e = cc.politique(corrige(src, "question_des_codes_sautee"))
        self.assertIn("7.4.b : revue complète des opérations avant la question des codes", e)
        self.assertEqual(cc.politique(corrige(fraude(), "question_des_codes_sautee")), [])

    def test_message_insere_trop_long(self):
        c = corrige(fraude(), "question_des_codes_sautee")
        c["correction"]["tours"][0]["apres"] = "mot " * 81 + "?"
        self.assertTrue(any(x.startswith("1 :") for x in cc.politique(c)))

    def test_deblocage_non_dit(self):
        c = corrige(egaree(), "affirmation_inventee")
        c["messages"][-1] = agent("Votre carte est bloquée temporairement.")
        self.assertTrue(any("déblocage" in x for x in cc.politique(c)))


class Relecture(unittest.TestCase):
    def test_lire(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("# relecture\nW1-plusieurs-04#1~c1  valide  # ok\nS1-egaree-01#2~c1 rejete # non\nX#3~c1 ?\n")
        try:
            self.assertEqual(cc.lire_relecture(f.name), {"W1-plusieurs-04#1~c1": "valide", "S1-egaree-01#2~c1": "rejete"})
        finally:
            os.unlink(f.name)


class Rejeu(unittest.TestCase):
    """Une vraie tâche du banc : la solution de référence jouée sur la base générée, puis la question des codes insérée."""

    @classmethod
    def setUpClass(cls):
        cc.silence()
        os.environ["BANQUE_VARIANTE"] = "aucune"
        from mcp_banque.banque import correcteur as co
        from mcp_banque.banque.taches import instance
        cls.inst = inst = instance("W1-plusieurs-04", 3)
        env = co._env(inst.db)
        a = Appels()
        ms = [SYSTEME, ACCUEIL, client("Je ne reconnais pas ce paiement."), agent("Date de naissance et code postal ?"),
              client("Voici.")]
        sorties = {}
        for k, e in enumerate(inst.solution):
            ok, r = co._executer(env, e["outil"], e["args"])
            assert ok, (e, r)
            sorties[e["outil"]] = r
            if e["outil"] == "bloquer_carte":
                ids = inst.solution[-1]["args"]["operation_ids"]
                montants = [cc.montant_fr(inst.db["operations"][i]["montant"]) for i in ids]
                ms += [agent("Les reconnaissez-vous ?"), client("Je ne reconnais pas " + ", ".join(montants) + "."),
                       agent("Je vais bloquer définitivement votre carte. D'accord ?"), client("Oui.")]
            ms += a.appel((e["outil"], e["args"], r))
        d = sorties["ouvrir_dossier_fraude"]
        ms += [agent(f"Dossier {d['dossier_id']} : {cc.montant_fr(d['montant_rembourse'])} remboursés le "
                     f"{cc.date_fr(d['date_remboursement'])}.")]
        cls.src = {"id": "W1-plusieurs-04#3", "tache": "W1-plusieurs-04", "scenario": "W1", "graine": 3, "numero": 1,
                   "messages": ms}

    def test_source_parfaite_et_correction_identique(self):
        self.assertEqual(cc.rejouer(self.src, self.src), [])
        c = corrige(self.src, "question_des_codes_sautee", self.inst.consigne)
        self.assertEqual(cc.rejouer(self.src, c), [])

    def test_resultat_trafique(self):
        c = corrige(self.src, "question_des_codes_sautee", self.inst.consigne)
        k = max(i for i, m in enumerate(c["messages"]) if m["role"] == "tool")
        c["messages"][k] = dict(c["messages"][k], content=c["messages"][k]["content"].replace("2026-11-16", "2026-11-17"))
        e = cc.rejouer(self.src, c)
        self.assertTrue(any("résultats d'outils différents" in x for x in e), e)
        self.assertTrue(any(x.startswith("rejeu ouvrir_dossier_fraude") for x in e), e)

    def test_appel_retire(self):
        c = corrige(self.src, "question_des_codes_sautee", self.inst.consigne)
        i = max(k for k, m in enumerate(c["messages"]) if m.get("tool_calls"))
        c["messages"] = c["messages"][:i] + [m for m in c["messages"][i + 1:] if m["role"] != "tool"]
        e = cc.rejouer(self.src, c)
        self.assertIn("appels différents de la source", e)
        self.assertTrue(any(x.startswith("verdict du correcteur") for x in e), e)


if __name__ == "__main__":
    unittest.main()
