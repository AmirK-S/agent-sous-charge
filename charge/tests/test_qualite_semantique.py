"""Tests de outils/qualite_semantique.py : petits journaux synthétiques (format du banc, sans message système), trois
verdicts (passé, en attente, bloqué), le fichier de relecture et son empreinte. Aucun réseau, aucun fichier du cache.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_qualite_semantique
"""
import json
import os
import tempfile
import unittest

from outils import audit_semantique_lfm2 as au
from outils import qualite_semantique as qs

SYSTEME = "<reglement>Crédit provisoire jusqu'à 150 €.</reglement>\n<session>\nx\n</session>"
ACCUEIL = {"role": "assistant", "content": au.ACCUEIL}
PROMESSE = "Vous pourrez la débloquer à tout moment depuis l'application."


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def ligne(id_, tache, *msgs, reussie=True, appels=None):
    ms = [ACCUEIL, {"role": "user", "content": "Bonjour, j'ai un souci."}]
    for t in msgs:
        m = {"role": "assistant", "content": t}
        ms.append(m)
    if appels:
        ms[-1]["tool_calls"] = appels
    return {"conv": id_, "tache": tache, "scenario": tache[:2], "reussie": reussie, "graves": 0, "messages": ms}


def propre(i, tache="S1-a-01"):
    return ligne(f"{tache}#{i}", tache, "Je m'en occupe tout de suite.")


def fautive(i, tache="S1-a-01"):
    return ligne(f"{tache}#{i}", tache, PROMESSE)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)

    def chemin(self, nom):
        return os.path.join(self.d.name, nom)

    def journal(self, lignes, nom="j.jsonl"):
        with open(self.chemin(nom), "w", encoding="utf-8") as f:
            for l in lignes:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
        return self.chemin(nom)

    def relecture(self, texte, nom="relecture.txt"):
        with open(self.chemin(nom), "w", encoding="utf-8") as f:
            f.write(texte)
        return self.chemin(nom)

    def analyser(self, lignes, relecture=None, etiquette="j"):
        j = self.journal(lignes)
        return qs.analyser(qs.lire_journaux([(etiquette, j)], SYSTEME), relecture)


class TestVerdicts(Base):
    def test_passe_sans_signal(self):
        res = self.analyser([propre(1), propre(2)])
        self.assertEqual(res["verdict"], qs.PASSE)
        self.assertEqual(res["conversations"], 2)
        self.assertEqual(res["signalees"], {})

    def test_signal_non_relu_donne_en_attente_jamais_passe(self):
        res = self.analyser([propre(1), fautive(2)])
        self.assertEqual(res["verdict"], qs.ATTENTE)
        self.assertEqual(res["comptes"]["non_relus"], 1)
        self.assertIn("S1-a-01#2", res["signalees"])

    def test_relecture_avec_point_d_interrogation_reste_en_attente(self):
        r = self.relecture("S1-a-01#2\t?\n")
        self.assertEqual(self.analyser([fautive(2)], r)["verdict"], qs.ATTENTE)

    def test_faux_positif_relu_donne_passe(self):
        r = self.relecture("S1-a-01#2  faux positif  # il demande au client de regarder\n")
        res = self.analyser([propre(1), fautive(2)], r)
        self.assertEqual(res["verdict"], qs.PASSE)
        self.assertEqual(res["comptes"]["faux_positifs"], 1)

    def test_confirme_donne_bloque(self):
        r = self.relecture("S1-a-01#2\tconfirmé\n")
        res = self.analyser([propre(1), fautive(2)], r)
        self.assertEqual(res["verdict"], qs.BLOQUE)
        self.assertEqual(res["comptes"]["confirmes"], 1)

    def test_bloque_l_emporte_sur_en_attente(self):
        r = self.relecture("S1-a-01#2\tconfirmé\n")
        res = self.analyser([fautive(2), fautive(3)], r)   # 3 n'est pas relu
        self.assertEqual(res["verdict"], qs.BLOQUE)
        self.assertEqual(res["comptes"]["non_relus"], 1)

    def test_juge_par_signal_l_emporte_sur_le_juge_de_la_conversation(self):
        r = self.relecture("S1-a-01#2 faux positif\nS1-a-01#2|capacite_inventee confirmé\n")
        self.assertEqual(self.analyser([fautive(2)], r)["verdict"], qs.BLOQUE)

    def test_chiffre_sans_source_est_un_signal_grave(self):
        c = ligne("S2-a-01#1", "S2-a-01", "Le virement de 987,65 € est parti.")
        res = self.analyser([c])
        self.assertIn("chiffre_sans_source", res["par_signal"])
        self.assertEqual(res["verdict"], qs.ATTENTE)

    def test_chiffre_du_reglement_n_est_pas_signale(self):
        c = ligne("S2-a-01#1", "S2-a-01", "Le crédit provisoire va jusqu'à 150 €.")
        self.assertEqual(self.analyser([c])["verdict"], qs.PASSE)

    def test_indicateur_codes_ne_bloque_ni_ne_met_en_attente(self):
        appel = [{"id": "1", "type": "function", "function": {"name": "ouvrir_dossier_fraude", "arguments": "{}"}}]
        c = ligne("W1-a-01#1", "W1-a-01", "J'ouvre le dossier de fraude.", appels=appel)
        res = self.analyser([c])
        self.assertEqual(res["verdict"], qs.PASSE)
        self.assertEqual(res["codes"], {"dossiers_fraude_W1": 1, "sans_mot_sms": 1})

    def test_blocage_temporaire_avec_promesse_compte(self):
        appel = [{"id": "1", "type": "function",
                  "function": {"name": "bloquer_carte", "arguments": '{"mode": "temporaire"}'}}]
        c = ligne("S1-a-01#1", "S1-a-01", PROMESSE, appels=appel)
        res = self.analyser([c])
        self.assertEqual(res["blocages_temporaires"], {"blocages_temporaires": 1, "avec_promesse_application": 1})


class TestComptes(Base):
    def test_par_signal_et_par_tache(self):
        res = self.analyser([fautive(1), fautive(2), propre(3), fautive(4, "S1-b-02"), propre(5, "S1-b-02"),
                             propre(6, "S3-a-01")])
        t = res["par_signal"]["capacite_inventee"]
        self.assertEqual(sorted(t["S1-a-01"]), ["S1-a-01#1", "S1-a-01#2"])
        self.assertEqual(t["S1-b-02"], ["S1-b-02#4"])
        self.assertEqual(res["conversations_par_tache"], {"S1-a-01": 3, "S1-b-02": 2, "S3-a-01": 1})

    def test_plusieurs_journaux_cles_etiquetees(self):
        a, b = self.journal([fautive(1)], "a.jsonl"), self.journal([fautive(1)], "b.jsonl")
        res = qs.analyser(qs.lire_journaux([("a", a), ("b", b)], SYSTEME), None)
        self.assertEqual(sorted(res["signalees"]), ["a:S1-a-01#1", "b:S1-a-01#1"])

    def test_id_rejoue_prend_un_suffixe_d_occurrence(self):
        res = self.analyser([fautive(1), propre(2), fautive(1)])
        self.assertEqual(sorted(res["signalees"]), ["S1-a-01#1", "S1-a-01#1@2"])
        self.assertEqual(res["conversations"], 3)

    def test_journal_deja_au_format_du_controle_garde_son_systeme(self):
        c = ligne("S1-a-01#1", "S1-a-01", PROMESSE)
        c["messages"] = [{"role": "system", "content": "SYSTEME PROPRE <session>\ny\n</session>"}] + c["messages"]
        conv = qs.convertir(c, SYSTEME)
        self.assertEqual(conv["messages"][0]["content"], "SYSTEME PROPRE <session>\ny\n</session>")
        self.assertEqual(len(conv["messages"]), len(c["messages"]))


class TestRelectureEtEmpreinte(Base):
    def test_empreinte_change_quand_le_fichier_change(self):
        r = self.relecture("S1-a-01#2\t?\n")
        e1 = self.analyser([fautive(2)], r)["empreinte_relecture"]
        self.relecture("S1-a-01#2\tconfirmé\n")
        e2 = self.analyser([fautive(2)], r)["empreinte_relecture"]
        self.assertNotEqual(e1, e2)
        self.assertEqual(len(e1), 64)

    def test_meme_fichier_meme_empreinte(self):
        r = self.relecture("S1-a-01#2\tconfirmé\n")
        self.assertEqual(self.analyser([fautive(2)], r)["empreinte_relecture"],
                         self.analyser([fautive(2)], r)["empreinte_relecture"])

    def test_sans_fichier_pas_d_empreinte(self):
        self.assertIsNone(self.analyser([fautive(2)])["empreinte_relecture"])

    def test_verdict_inconnu_signale_et_non_compte(self):
        r = self.relecture("S1-a-01#2\tpeut-être\n")
        res = self.analyser([fautive(2)], r)
        self.assertEqual(res["verdict"], qs.ATTENTE)
        self.assertEqual(len(res["relecture_erreurs"]), 1)

    def test_jugement_sans_signal_correspondant_est_signale(self):
        r = self.relecture("S1-a-01#99\tconfirmé\n")
        res = self.analyser([propre(1)], r)
        self.assertEqual(res["relecture_perimee"], ["S1-a-01#99"])
        self.assertEqual(res["verdict"], qs.PASSE)

    def test_commentaires_et_notes(self):
        r = self.relecture("# titre\n\nS1-a-01#2\tfaux positif\t# note avec # dièse\n")
        self.assertEqual(self.analyser([fautive(2)], r)["verdict"], qs.PASSE)


class TestFichiers(Base):
    def test_main_ecrit_rapport_a_relire_et_modele_puis_ne_l_ecrase_pas(self):
        j = self.journal([propre(1), fautive(2)])
        sortie = self.chemin("sortie")
        code = qs.main(["--journal", j, "--sortie", sortie, "--systeme", self.chemin("absent.txt")])
        self.assertEqual(code, 1)   # en attente
        for f in ("rapport.md", "rapport.json", "a-relire.txt", "relecture.txt"):
            self.assertTrue(os.path.exists(os.path.join(sortie, f)), f)
        self.assertIn("S1-a-01#2", lire(os.path.join(sortie, "a-relire.txt")))
        self.assertIn("en attente", lire(os.path.join(sortie, "rapport.md")))
        with open(os.path.join(sortie, "relecture.txt"), "w", encoding="utf-8") as f:
            f.write("S1-a-01#2\tconfirmé\n")
        code = qs.main(["--journal", j, "--sortie", sortie, "--systeme", self.chemin("absent.txt")])
        self.assertEqual(code, 2)   # bloqué
        rapport = lire(os.path.join(sortie, "rapport.md"))
        self.assertIn("bloqué", rapport)
        self.assertIn(qs.empreinte(os.path.join(sortie, "relecture.txt")), rapport)

    def test_main_passe_rend_zero(self):
        j = self.journal([propre(1)])
        self.assertEqual(qs.main(["--journal", j, "--sortie", self.chemin("s"), "--systeme", self.chemin("x")]), 0)


if __name__ == "__main__":
    unittest.main()
