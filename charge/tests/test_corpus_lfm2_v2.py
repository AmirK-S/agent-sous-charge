"""Tests de outils/corpus_lfm2_v2.py (venv du banc) : la phrase fausse et ses variantes (détectée, corrigée, refusée sans
règle, formes justes laissées), l'origine des cibles (31b, 31b_contexte_corrige, correction) et des messages, la source
refaite depuis les tours, l'alignement provoqué en écart, et la porte du v2 fermée par chaque défaut (corrections non
épinglées, origines différentes, contrôle du v2 jamais vu, version). Le v1 et ses tests ne changent pas.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_corpus_lfm2_v2
"""
import json
import os
import pathlib
import tempfile
import unittest

from outils import corpus_lfm2 as v1
from outils import corpus_lfm2_v2 as v2

SYSTEME = {"role": "system", "content": "règlement"}
ACCUEIL = {"role": "assistant", "content": "Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?"}


def client(t):
    return {"role": "user", "content": t}


def agent(t, appels=None):
    m = {"role": "assistant", "content": t}
    if appels:
        m["tool_calls"] = appels
    return m


def appel(i, nom, args):
    return {"id": i, "type": "function", "function": {"name": nom, "arguments": json.dumps(args)}}


def resultat(i, r):
    return {"role": "tool", "tool_call_id": i, "content": json.dumps(r)}


def egaree(fin="Votre carte CB-1 est désormais bloquée temporairement pour le motif perte. Vous pourrez la débloquer dès "
                "que vous l'aurez retrouvée.", milieu="Je vais bloquer temporairement votre carte. Confirmez-vous ?"):
    return [SYSTEME, ACCUEIL, client("J'ai égaré ma carte."), agent("Votre date de naissance ?"), client("01/01/1980, 75001"),
            agent(None, [appel("appel_1", "verifier_identite", {"client_id": "1"})]), resultat("appel_1", {"ok": True}),
            agent(milieu), client("Oui."),
            agent(None, [appel("appel_2", "bloquer_carte", {"carte_id": "CB-1"})]), resultat("appel_2", {"ok": True}),
            agent(fin)]


class TestPhrase(unittest.TestCase):
    def test_formes_fausses_detectees(self):
        for t in ("Vous pourrez la débloquer dès que vous l'aurez retrouvée.",
                  "Cela vous permettra de la réactiver vous-même si vous la retrouvez.",
                  "Cela vous permettra de la réactiver si vous la retrouvez, sans commander de nouvelle carte.",
                  "Vous pouvez la réactiver quand vous voulez.", "Vous pourrez ensuite la débloquer.",
                  "Vous serez en mesure de la réactiver.", "Vous pourrez alors facilement la débloquer."):
            self.assertTrue(v2.RE_FAUSSE_PROMESSE.search(t), t)

    def test_formes_justes_laissees(self):
        """Le déblocage demandé à l'agent, et la commande après un changement d'adresse (mots du règlement, 4.4)."""
        for t in (v2.PHRASE_JUSTE, "Si vous retrouvez votre carte, vous pourrez me demander de la débloquer.",
                  "Une fois votre adresse mise à jour, vous pourrez commander votre nouvelle carte.",
                  "Vous pouvez l'utiliser à nouveau.", "Je vais débloquer votre carte CB se terminant par 1234.",
                  "Si vous la retrouvez, revenez dans ce chat : elle sera débloquée à votre demande."):
            self.assertIsNone(v2.RE_FAUSSE_PROMESSE.search(t), t)

    def test_correction_fin_et_milieu(self):
        ms = egaree(milieu="Je vais la bloquer. Cela vous permettra de la réactiver vous-même si vous la retrouvez.\n\n"
                           "Confirmez-vous ?")
        r = v2.corriger_phrase(ms)
        self.assertEqual([t["message"] for t in r["tours"]], [7, 11])
        self.assertTrue(r["messages"][11]["content"].endswith(v2.PHRASE_JUSTE))
        self.assertIn(v2.PHRASE_JUSTE + "\n\nConfirmez-vous ?", r["messages"][7]["content"])
        self.assertFalse(any(v2.phrases_fausses({"messages": r["messages"]})))
        self.assertEqual(ms[11]["content"], egaree()[11]["content"])           # la source n'est pas touchée

    def test_variante_sans_regle_refusee(self):
        with self.assertRaises(v2.Refus):
            v2.corriger_phrase(egaree(fin="Bloquée. Vous pouvez la réactiver quand vous voulez."))
        with self.assertRaises(v2.Refus):
            v2.corriger_phrase(egaree(fin="Bloquée. " + v2.PHRASE_JUSTE))

    def test_marques_comme_l_outil(self):
        """Les marques des messages que l'outil de correction pose sont celles que le v2 recalcule."""
        from outils import corrections_corpus as cc
        ms = egaree()
        rec = {"id": "S1-egaree-01#1", "tache": "S1-egaree-01", "scenario": "S1", "graine": 1, "numero": 0, "messages": ms}
        corr = v2.corriger_phrase(ms)
        org = [[]] + [[True] * len(m.get("tool_calls") or []) for m in ms[1:]]
        e = cc.enregistrement(rec, v2.RAISON_PHRASE, corr, org)
        self.assertEqual(e["origine_messages"], v2.origine_messages_attendue(e["messages"], corr["tours"]))
        self.assertEqual(e["origines_appels"], org)


class TestOrigines(unittest.TestCase):
    def insertion(self):
        """Une question insérée avant le message 7 (agent), sa réponse (client) ; le message final remplacé."""
        src = egaree()
        corr = src[:7] + [agent("Une question de sécurité ?"), client("Non.")] + src[7:]
        corr[13] = agent("Bloquée. " + v2.PHRASE_JUSTE)
        tours = [{"message": 7, "nature": "insere_agent", "apres": corr[7]["content"]},
                 {"message": 8, "nature": "insere_client", "apres": "Non."},
                 {"message": 13, "nature": "remplace", "avant": src[11]["content"], "apres": corr[13]["content"]}]
        return src, corr, tours

    def test_origines_cibles(self):
        src, corr, tours = self.insertion()
        # cibles : 3, 5 (avant l'insertion), 7 (insérée), 9, 11 (après), 13 (remplacée)
        self.assertEqual(v2.cibles(corr), [3, 5, 7, 9, 11, 13])
        self.assertEqual(v2.origines_cibles(corr, tours),
                         ["31b", "31b", "correction", "31b_contexte_corrige", "31b_contexte_corrige", "correction"])
        self.assertEqual(v2.origines_cibles(src, []), ["31b"] * 5)
        o = v2.origine_messages_attendue(corr, tours)
        self.assertEqual((o[7], o[8], o[13], o[9], o[2]), ("correction", "client_synthetique", "correction", "31b", "client_robot"))

    def test_source_refaite(self):
        src, corr, tours = self.insertion()
        self.assertEqual(v2.source_reconstruite(corr, tours), src)
        c = v1.Constats()
        self.assertTrue(v2.controler_alignement(src, corr, tours, c, "x"))
        self.assertEqual(sum(c.ecarts.values()), 0)

    def test_appel_change_hors_tours(self):
        src, corr, tours = self.insertion()
        corr[11] = agent(None, [appel("appel_2", "bloquer_carte", {"carte_id": "CB-2"})])
        c = v1.Constats()
        self.assertFalse(v2.controler_alignement(src, corr, tours, c, "x"))
        self.assertGreater(c.ecarts["corrections_alignement"], 0)

    def test_texte_change_hors_tours(self):
        src, corr, tours = self.insertion()
        corr[3] = agent("Autre chose ?")
        c = v1.Constats()
        self.assertFalse(v2.controler_alignement(src, corr, tours, c, "x"))

    def test_insertion_avec_appel_refusee(self):
        src, corr, tours = self.insertion()
        corr[7] = agent("Une question ?", [appel("appel_9", "consulter_client", {})])
        c = v1.Constats()
        self.assertFalse(v2.controler_alignement(src, corr, tours, c, "x"))

    def test_fusionner_constats(self):
        a = {"x": {"vus": 2, "ecarts": 1, "exemples": ["e1"]}}
        b = {"x": {"vus": 3, "ecarts": 0, "exemples": []}, "y": {"vus": 1, "ecarts": 0, "exemples": []}}
        self.assertEqual(v2.fusionner_constats(a, b), {"x": {"vus": 5, "ecarts": 1, "exemples": ["e1"]},
                                                       "y": {"vus": 1, "ecarts": 0, "exemples": []}})

    def test_corrections_epinglees(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "c.jsonl"
            f.write_text(json.dumps({"id": "a~c1"}) + "\n")
            c = v1.Constats()
            self.assertEqual(len(v2.charger_corrections(c, ((f, v1.empreinte_fichier(f)),))), 1)
            self.assertEqual(sum(c.ecarts.values()), 0)
            c = v1.Constats()
            v2.charger_corrections(c, ((f, "0" * 64), (pathlib.Path(d) / "absent.jsonl", None)))
            self.assertEqual(c.ecarts["corrections_epinglees"], 2)


class TestPorteV2(unittest.TestCase):
    """La porte du v1 (miniature, comme charge/tests/test_corpus_lfm2.py) aux effectifs du v2, plus ses contrôles."""
    N = 3
    EPINGLEES = {"a.jsonl": "1" * 64, "b.jsonl": "2" * 64}

    def setUp(self):
        self.d = tempfile.mkdtemp()
        seqs = [{"id": "a#1", "k": 0, "input_ids": [1, 5, 6, 7], "cibles": [[3, 4]], "messages_cibles": [3], "n": 4,
                 "n_cibles": 1, "origine": "31b", "origines_cibles": ["31b"]},
                {"id": "a#1", "k": 1, "input_ids": [1, 5, 9, 7, 8, 6, 9, 7], "cibles": [[2, 4], [6, 8]],
                 "messages_cibles": [5, 7], "n": 8, "n_cibles": 4, "origine": "31b", "origines_cibles": ["31b", "31b"]},
                {"id": "b#2~c1", "k": 0, "input_ids": [1, 6, 7], "cibles": [[2, 3]], "messages_cibles": [3], "n": 3,
                 "n_cibles": 1, "origine": "correction", "origines_cibles": ["correction"]},
                {"id": "c#3~c1", "k": 0, "input_ids": [1, 6, 7, 9, 7], "cibles": [[2, 3], [4, 5]], "messages_cibles": [3, 5],
                 "n": 5, "n_cibles": 2, "origine": "correction", "origines_cibles": ["correction", "31b_contexte_corrige"]}]
        self.ecrire("corpus.jsonl", seqs)
        self.ecrire("relus.jsonl", [{"id": i, "messages": []} for i in ("a#1", "b#2~c1", "c#3~c1")])
        base = [SYSTEME, ACCUEIL, client("x")]
        a1 = {"id": "a#1", "messages": base + [agent("1"), client("y"), agent("2"), client("z"), agent("3")]}
        self.ecrire("source.jsonl", [
            dict(a1, origine="31b", cibles_origine=["31b"] * 3),
            {"id": "b#2~c1", "origine": "correction", "messages": base + [agent("inséré")],
             "provenance": {"source_id": "b#2", "tours": [{"message": 3, "nature": "insere_agent", "apres": "inséré"}]}},
            {"id": "c#3~c1", "origine": "correction", "messages": base + [agent("corrigé"), client("y"), agent("2")],
             "provenance": {"source_id": "c#3", "tours": [{"message": 3, "nature": "remplace", "avant": "faux", "apres": "corrigé"}]}}])
        # la source du v1 (miniature) : a#1 reprise, b#2 remplacée à sa place ; c#3 est une exclue du v1
        self.ecrire("source-v1.jsonl", [a1, {"id": "b#2", "messages": base + [agent("faux")]}])

    def tearDown(self):
        import shutil
        shutil.rmtree(self.d)

    def ecrire(self, nom, lignes):
        with open(os.path.join(self.d, nom), "w") as f:
            for x in lignes:
                f.write(json.dumps(x) + "\n")

    def complet(self):
        f = v1.constater_fichiers(pathlib.Path(self.d))

        def tout(*listes):
            return {"constats": {n: {"vus": 3, "ecarts": 0, "exemples": []} for l in listes for n in l}}
        po = {"31b": 3, "31b_contexte_corrige": 1, "correction": 2}
        p = dict(tout(v1.CONTROLES_PROVENANCE, v2.CONTROLES_V2_PROVENANCE), conversations=self.N, version="v2",
                 source_sha256=f["source_sha256"], outils_sha256=f["outils_sha256"], exclusions_sha256=v1.EXCLUSIONS_SHA256,
                 corrections={"fichiers": dict(self.EPINGLEES)}, conversations_corrigees=2, cibles_par_origine=dict(po))
        c = dict(tout(v1.CONTROLES_CONSTRUCTION, v2.CONTROLES_V2_CONSTRUCTION), conversations=self.N, limite=None,
                 longueur_max=9000, flux=True, cibles=6, sequences=4, jetons_cibles=8, corpus_sha256=f["corpus_sha256"],
                 relus_sha256=f["relus_sha256"], source_sha256=f["source_sha256"], outils_sha256=f["outils_sha256"],
                 version="v2", conversations_corrigees=2, cibles_par_origine=dict(po),
                 jetons_cibles_par_origine={"31b": 5, "31b_contexte_corrige": 1, "correction": 2})
        r = dict(tout(v1.CONTROLES_REJEU), conversations=self.N, reussies=self.N, relus_sha256=f["relus_sha256"],
                 source_sha256=f["source_sha256"], outils_sha256=f["outils_sha256"], version="v2")
        return p, c, r

    def juger(self, p, c, r):
        d = pathlib.Path(self.d)
        sv1 = d / "source-v1.jsonl"
        base = v2.constater_base_v1(d, source_v1=sv1, sha_v1=v1.empreinte_fichier(sv1))
        return v2.juger(p, c, r, fichiers=v1.constater_fichiers(d), origines=v2.constater_origines(d), attendues=self.N,
                        cibles_attendues=6, corrigees=2, epinglees=self.EPINGLEES, base=base)

    def test_base_du_v1_changee(self):
        """Une conversation du 31B modifiée dans la source du v2 (empreintes du v2 mises à jour) : la porte la
        recompare à la source du v1 et ferme ; sans relecture de la base, elle ferme aussi."""
        p, c, r = self.complet()
        with open(os.path.join(self.d, "source.jsonl")) as f:
            src = [json.loads(x) for x in f]
        src[0]["messages"][3]["content"] = "autre"
        self.ecrire("source.jsonl", src)
        for x in (p, c, r):
            x["source_sha256"] = v1.empreinte_fichier(os.path.join(self.d, "source.jsonl"))
        self.assertEqual(self.echecs(p, c, r), {"v2.base_v1_fichier"})
        p, c, r = self.complet()
        self.assertIn("v2.base_v1_fichier", {x["controle"] for x in v2.juger(p, c, r)["controles"] if not x["ok"]})

    def corpus(self):
        with open(os.path.join(self.d, "corpus.jsonl")) as f:
            return [json.loads(x) for x in f]

    def test_permutation_qui_garde_les_totaux(self):
        """(Sol, 1re relecture) deux origines échangées dans une conversation, cibles de même longueur : les totaux
        sont les mêmes, la relecture cible par cible ferme la porte."""
        p, c, r = self.complet()
        seqs = self.corpus()
        seqs[3]["origines_cibles"] = ["31b_contexte_corrige", "correction"]
        self.ecrire("corpus.jsonl", seqs)
        c["corpus_sha256"] = v1.empreinte_fichier(os.path.join(self.d, "corpus.jsonl"))
        self.assertEqual(self.echecs(p, c, r), {"v2.origines_fichier"})

    def test_origine_de_conversation_fausse(self):
        p, c, r = self.complet()
        seqs = self.corpus()
        seqs[2]["origine"] = "31b"
        self.ecrire("corpus.jsonl", seqs)
        c["corpus_sha256"] = v1.empreinte_fichier(os.path.join(self.d, "corpus.jsonl"))
        self.assertIn("v2.origines_fichier", self.echecs(p, c, r))

    def test_phrase_fausse_dans_la_source(self):
        p, c, r = self.complet()
        with open(os.path.join(self.d, "source.jsonl")) as f:
            src = [json.loads(x) for x in f]
        src[0]["messages"][-1]["content"] = "Vous pourrez ensuite la débloquer."
        self.ecrire("source.jsonl", src)
        for d in (p, c, r):
            d["source_sha256"] = v1.empreinte_fichier(os.path.join(self.d, "source.jsonl"))
        # la conversation du 31B changée est aussi vue par la relecture de la base du v1
        self.assertEqual(self.echecs(p, c, r), {"v2.phrase_absente_source", "v2.base_v1_fichier"})

    def echecs(self, p, c, r):
        return {x["controle"] for x in self.juger(p, c, r)["controles"] if not x["ok"]}

    def test_passe(self):
        self.assertEqual(self.echecs(*self.complet()), set())

    def test_corrections_non_epinglees(self):
        p, c, r = self.complet()
        p["corrections"]["fichiers"]["b.jsonl"] = "0" * 64
        self.assertEqual(self.echecs(p, c, r), {"v2.corrections_epinglees"})

    def test_controle_v2_jamais_vu(self):
        p, c, r = self.complet()
        del p["constats"]["phrase_deblocage_absente"]
        self.assertEqual(self.echecs(p, c, r), {"v2.provenance.phrase_deblocage_absente"})
        p, c, r = self.complet()
        c["constats"]["origines_cibles_coherentes"]["ecarts"] = 1
        self.assertIn("v2.construction.origines_cibles_coherentes", self.echecs(p, c, r))

    def test_origines_differentes(self):
        p, c, r = self.complet()
        p["cibles_par_origine"] = {"31b": 4, "correction": 1}
        self.assertEqual(self.echecs(p, c, r), {"v2.cibles_par_origine"})

    def test_fichier_sans_origine(self):
        """Une séquence du fichier qui perd l'origine d'une cible (ou une conversation du 31B marquée corrigée)."""
        p, c, r = self.complet()
        with open(os.path.join(self.d, "corpus.jsonl")) as f:
            seqs = [json.loads(x) for x in f]
        seqs[1]["origines_cibles"] = ["31b"]
        self.ecrire("corpus.jsonl", seqs)
        self.assertIn("v2.origines_fichier", self.echecs(p, c, r))
        seqs[1]["origines_cibles"] = ["31b", "correction"]
        self.ecrire("corpus.jsonl", seqs)
        self.assertIn("v2.origines_fichier", self.echecs(p, c, r))

    def test_corrigees(self):
        p, c, r = self.complet()
        c["conversations_corrigees"] = 1
        self.assertEqual(self.echecs(p, c, r), {"v2.conversations_corrigees"})

    def test_version_et_effectifs_du_v1(self):
        p, c, r = self.complet()
        r["version"] = None
        self.assertEqual(self.echecs(p, c, r), {"v2.version"})
        p, c, r = self.complet()                     # la porte du v1 reste dedans : un écart du rejeu ferme tout
        r["constats"]["rejeu_verdict_identique"]["ecarts"] = 1
        self.assertEqual(self.echecs(p, c, r), {"rejeu.rejeu_verdict_identique"})

    def test_sortie_du_v1_refusee(self):
        self.assertEqual(v2.main(["porte", "--sortie", str(v1.SORTIE)]), 2)


class TestConstantes(unittest.TestCase):
    def test_v1_intact(self):
        """Le v2 n'écrit jamais dans le dossier du v1 et ne change aucune constante du v1."""
        self.assertNotEqual(v2.SORTIE.resolve(), v1.SORTIE.resolve())
        self.assertEqual((v1.ATTENDUES, v1.CIBLES_GEMMA, v1.EXCLUSIONS_SHA256[:12]), (2513, 13519, "2b7a2603a812"))
        self.assertEqual(v2.ATTENDUES, v1.ATTENDUES + 35 - v2.EXCLUES_PHRASE)

    def test_cibles_des_corrections(self):
        """Les 228 cibles ajoutées sont celles du fichier de corrections, comptées sans la construction."""
        if not v2.CORRECTIONS.exists():
            self.skipTest("fichier de corrections absent")
        n = 0
        for x in v1.lire_jsonl(v2.CORRECTIONS):
            n += len(v2.cibles([SYSTEME] + x["messages"]))
        self.assertEqual(v1.CIBLES_GEMMA + n, v2.CIBLES)


if __name__ == "__main__":
    unittest.main()
