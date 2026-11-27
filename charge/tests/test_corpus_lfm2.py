import hashlib
"""Tests de outils/corpus_lfm2.py côté banc (venv du banc) : fuites, doublons, découpage aux appels enchaînés, porte, et
rejeu à blanc contre l'environnement bancaire (une conversation réelle de l'export du 17/11, si elle est sur le disque),
chacun fait échouer exprès. Les contrôles du tokenizer, du gabarit et de l'analyseur de vLLM sont dans
outils/test_corpus_lfm2_lfm2.py (venv CPU de vLLM).

  PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -W ignore -m unittest charge.tests.test_corpus_lfm2
"""
import copy
import json
import os
import unittest

from outils import corpus_lfm2 as cl


def rec(tache="S1-a-01", graine=7, scenario="S1", messages=None):
    return {"id": f"{tache}#{graine}", "tache": tache, "graine": graine, "scenario": scenario,
            "messages": messages or [{"role": "user", "content": f"bonjour {tache} {graine}"}]}


class TestFuitesDoublons(unittest.TestCase):
    DEV = {"S1-a-01": "S1", "S1-b-01": "S1"}

    def fuites(self, r, test=(), reservees=(), exclues=(), qualite=()):
        c = cl.Constats()
        cl.controler_fuites([r], self.DEV, set(test), set(reservees), set(exclues), set(qualite), c)
        return {k for k, v in c.resume().items() if v["ecarts"]}

    def test_temoin(self):
        self.assertEqual(self.fuites(rec()), set())

    def test_tache_de_test(self):
        self.assertIn("fuite_tache_test", self.fuites(rec(), test={"S1-a-01"}))

    def test_tache_hors_dev_ou_scenario_faux(self):
        self.assertIn("fuite_tache_dev", self.fuites(rec(tache="S9-x-01")))
        self.assertIn("fuite_tache_dev", self.fuites(rec(scenario="W1")))

    def test_tache_reservee(self):
        self.assertIn("fuite_tache_reservee", self.fuites(rec(), reservees={"S1-a-01"}))

    def test_graine_de_qualite(self):
        """Une graine de conversation des qualités (graine 2026), même sous une autre tâche, est refusée."""
        from outils.distillation_donnees import graines_de_conversation
        g = graines_de_conversation(2026, 5)[3]
        self.assertIn("fuite_graine_qualite", self.fuites(rec(graine=g), exclues=set(graines_de_conversation(2026, 50))))

    def test_conversation_de_qualite_sur_disque(self):
        self.assertIn("fuite_conversation_qualite", self.fuites(rec(), qualite={("S1-a-01", "7")}))

    def test_identifiant(self):
        r = rec()
        r["id"] = "S1-a-01#8"
        self.assertIn("fuite_identifiant", self.fuites(r))

    def doublons(self, recs):
        c = cl.Constats()
        cl.controler_doublons(recs, c)
        return {k for k, v in c.resume().items() if v["ecarts"]}

    def test_doublons(self):
        a, b = rec(), rec(graine=8)
        self.assertEqual(self.doublons([a, b]), set())
        self.assertIn("doublon_identifiant", self.doublons([a, copy.deepcopy(a)]))
        self.assertIn("doublon_exact", self.doublons([a, dict(copy.deepcopy(a), id="autre")]))
        # même trajectoire à la casse et aux espaces près, sous une autre graine
        m = [{"role": "system", "content": "s"}, {"role": "user", "content": "Bonjour  S1-a-01 7"}]
        self.assertIn("doublon_trajectoire", self.doublons([a, rec(graine=9, messages=m)]))


class TestDoublonsEtQualites(unittest.TestCase):
    def test_doublon_arguments_reordonnes(self):
        """(Sol, démontré) mêmes arguments, autre ordre ou autres espaces JSON : c'est la même trajectoire."""
        def r(g, args):
            return rec(graine=g, messages=[{"role": "assistant", "content": None, "tool_calls": [
                {"id": "x", "type": "function", "function": {"name": "f", "arguments": args}}]}])
        c = cl.Constats()
        cl.controler_doublons([r(1, '{"a": 1, "b": 2}'), r(2, '{"b":2,"a":1}')], c)
        self.assertEqual(c.ecarts["doublon_trajectoire"], 1)
        c = cl.Constats()
        cl.controler_doublons([r(1, '{"a": 1}'), r(2, '{"a": 1.0}')], c)      # 1 et 1.0 restent différents
        self.assertEqual(c.ecarts["doublon_trajectoire"], 0)

    def test_registre_des_qualites(self):
        """(Sol, I7) une qualité protégée absente, illisible ou vide est un écart, jamais un ensemble vide en silence."""
        import pathlib
        import tempfile
        d = pathlib.Path(tempfile.mkdtemp())
        bon = d / "qualite" / "journal.jsonl"
        bon.parent.mkdir()
        bon.write_text(json.dumps({"type": "conversation", "conv": "S1-a-01#2026"}) + "\n")
        c = cl.Constats()
        self.assertEqual(cl.graines_qualite_sur_disque(c, d, protegees=(bon,)), {("S1-a-01", "2026")})
        self.assertEqual(c.ecarts["qualites_lisibles"], 0)
        c = cl.Constats()
        cl.graines_qualite_sur_disque(c, d, protegees=(bon, d / "absent" / "journal.jsonl"))
        self.assertEqual(c.ecarts["qualites_lisibles"], 1)
        (d / "qualite2").mkdir()
        (d / "qualite2" / "journal.jsonl").write_text("{pas du json\n")
        c = cl.Constats()
        cl.graines_qualite_sur_disque(c, d, protegees=(bon,))
        self.assertEqual(c.ecarts["qualites_lisibles"], 1)


class TestSequences(unittest.TestCase):
    def test_origines_et_coupure(self):
        msgs = [{"role": "system", "content": "s"}, {"role": "assistant", "content": "accueil"},
                {"role": "user", "content": "u"},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "x"}, {"id": "x-suite1"}]},
                {"role": "tool"}, {"role": "tool"}, {"role": "assistant", "content": "a"},
                {"role": "user", "content": "u2"}, {"role": "assistant", "content": "b"}]
        org = [[]] + cl.origines(msgs[1:])
        self.assertEqual(org[3], [True, False])
        s = cl.sequences(msgs, org)
        self.assertEqual([x["cibles"] for x in s], [[3], [6, 8]])
        self.assertEqual(s[0]["messages"][-1]["tool_calls"], [{"id": "x"}])          # l'enchaîné retiré de la cible
        self.assertEqual(s[1]["messages"][3]["tool_calls"], [{"id": "x"}, {"id": "x-suite1"}])   # gardé dans l'historique
        self.assertTrue(cl.est_enchaine("chatcmpl-tool-ab-suite12"))
        self.assertFalse(cl.est_enchaine("chatcmpl-tool-ab"))

    def test_preparation_branchee_pour_lfm2(self):
        """(Sol, 2e relecture, B3) les moteurs branchent la préparation du corpus quand le modèle servi est LFM2."""
        import inspect
        from charge import lfm2, moteur, moteur_multi
        self.assertIs(lfm2.preparer_pour("lfm2-8b-a1b"), lfm2.preparer)
        self.assertIs(lfm2.preparer_pour("LiquidAI/LFM2-8B-A1B"), lfm2.preparer)
        self.assertIsNone(lfm2.preparer_pour("gemma-4-26B-A4B-distille"))
        self.assertIsNone(lfm2.preparer_pour(None))
        for m in (moteur, moteur_multi):
            self.assertIn("preparer=preparer_pour(cfg.modele)", inspect.getsource(m))

    def test_code_de_seance(self):
        import pathlib
        c = cl.Constats()
        cl.controler_code_de_seance(c, pathlib.Path("/nulle/part.commit"))
        self.assertEqual(c.ecarts["code_de_seance_consignes"], 1)
        if cl.COMMIT_SEANCE.exists():
            c = cl.Constats()
            cl.controler_code_de_seance(c)
            self.assertEqual(sum(c.ecarts.values()), 0)

    def test_qualite_protegee_tronquee(self):
        """(Sol, 2e relecture, I7) un journal protégé tronqué mais valide : empreinte et effectif figés le voient."""
        import pathlib
        import tempfile
        d = pathlib.Path(tempfile.mkdtemp())
        j = d / "qualite" / "journal.jsonl"
        j.parent.mkdir()
        j.write_text(json.dumps({"type": "conversation", "conv": "S1-a-01#2026"}) + "\n")
        c = cl.Constats()
        cl.graines_qualite_sur_disque(c, d, protegees={j: (cl.empreinte_fichier(j), 1)})
        self.assertEqual(c.ecarts["qualites_integres"], 0)
        cl.graines_qualite_sur_disque(c, d, protegees={j: (cl.empreinte_fichier(j), 360)})
        self.assertEqual(c.ecarts["qualites_integres"], 1)

    def test_normalisation(self):
        m, n = cl.normaliser_assistant([{"role": "assistant", "content": "\nC'est fait. "},
                                        {"role": "user", "content": " garde "}, {"role": "assistant", "content": None}])
        self.assertEqual(n, 1)
        self.assertEqual([x["content"] for x in m], ["C'est fait.", " garde ", None])


class TestPorte(unittest.TestCase):
    N = 3          # une porte miniature : 3 conversations, 4 cibles

    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp()
        seqs = [{"id": "a#1", "k": 0, "input_ids": [1, 5, 6, 7], "cibles": [[3, 4]], "messages_cibles": [3], "n": 4, "n_cibles": 1},
                {"id": "a#1", "k": 1, "input_ids": [1, 5, 9, 7, 8, 6, 9, 7], "cibles": [[2, 4], [6, 8]], "messages_cibles": [5, 7],
                 "n": 8, "n_cibles": 4},
                {"id": "b#2", "k": 0, "input_ids": [1, 6, 7], "cibles": [[2, 3]], "messages_cibles": [3], "n": 3, "n_cibles": 1},
                {"id": "c#3", "k": 0, "input_ids": [1, 6, 9, 7], "cibles": [[2, 4]], "messages_cibles": [3], "n": 4, "n_cibles": 2}]
        self.ecrire("corpus.jsonl", seqs)
        self.ecrire("relus.jsonl", [{"id": i, "messages": []} for i in ("a#1", "b#2", "c#3")])
        self.ecrire("source.jsonl", [{"id": i} for i in ("a#1", "b#2", "c#3")])

    def tearDown(self):
        import shutil
        shutil.rmtree(self.d)

    def ecrire(self, nom, lignes):
        with open(os.path.join(self.d, nom), "w") as f:
            for x in lignes:
                f.write(json.dumps(x) + "\n")

    def complet(self):
        import pathlib
        f = cl.constater_fichiers(pathlib.Path(self.d))

        def tout(noms):
            return {"constats": {n: {"vus": 3, "ecarts": 0, "exemples": []} for n in noms}}
        p = dict(tout(cl.CONTROLES_PROVENANCE), conversations=self.N, source_sha256=f["source_sha256"], outils_sha256=f["outils_sha256"],
                 exclusions_sha256=cl.EXCLUSIONS_SHA256)
        c = dict(tout(cl.CONTROLES_CONSTRUCTION), conversations=self.N, limite=None, longueur_max=9000, flux=True,
                 cibles=5, sequences=4, jetons_cibles=8, corpus_sha256=f["corpus_sha256"], relus_sha256=f["relus_sha256"],
                 source_sha256=f["source_sha256"], outils_sha256=f["outils_sha256"])
        r = dict(tout(cl.CONTROLES_REJEU), conversations=self.N, reussies=self.N, relus_sha256=f["relus_sha256"],
                 source_sha256=f["source_sha256"], outils_sha256=f["outils_sha256"])
        return p, c, r

    def juger(self, p, c, r):
        import pathlib
        return cl.juger(p, c, r, attendues=self.N, fichiers=cl.constater_fichiers(pathlib.Path(self.d)), cibles_attendues=5)["ok"]

    def test_passe(self):
        self.assertTrue(self.juger(*self.complet()))

    def test_fichier_change_apres_validation(self):
        """(Sol, B1) un corpus remplacé, tronqué ou supprimé après les étapes ferme la porte."""
        p, c, r = self.complet()
        with open(os.path.join(self.d, "corpus.jsonl")) as f:
            lignes = f.readlines()
        with open(os.path.join(self.d, "corpus.jsonl"), "w") as f:
            f.writelines(lignes[:-1])
        self.assertFalse(self.juger(p, c, r))
        os.unlink(os.path.join(self.d, "corpus.jsonl"))
        self.assertFalse(self.juger(p, c, r))

    def test_jeton_change_structure_gardee(self):
        """(Sol, 3e relecture) un jeton changé, structure, effectifs et identifiants gardés : l'empreinte des octets lus
        ne correspond plus au rapport de construction."""
        p, c, r = self.complet()
        with open(os.path.join(self.d, "corpus.jsonl")) as f:
            seqs = [json.loads(x) for x in f]
        seqs[0]["input_ids"][1] = 51
        self.ecrire("corpus.jsonl", seqs)
        self.assertFalse(self.juger(p, c, r))

    def test_outils_changes(self):
        p, c, r = self.complet()
        r["outils_sha256"] = "0" * 64
        self.assertFalse(self.juger(p, c, r))

    def test_outils_empreinte_des_octets_compares(self):
        """(Sol, 4e relecture) l'empreinte rendue par la provenance est celle des octets comparés au banc, et un
        ordre de clés différent est un écart."""
        from outils import corpus_lfm2 as cl
        banc = [{"name": "f", "parameters": {"a": 1, "b": 2}}]
        a = json.dumps(banc, ensure_ascii=False).encode()
        c = cl.Constats()
        self.assertEqual(cl.controler_outils(a, banc, c), hashlib.sha256(a).hexdigest())
        self.assertEqual(sum(c.ecarts.values()), 0)
        b = json.dumps([{"name": "f", "parameters": {"b": 2, "a": 1}}], ensure_ascii=False).encode()
        c = cl.Constats()
        self.assertEqual(cl.controler_outils(b, banc, c), hashlib.sha256(b).hexdigest())
        self.assertEqual(c.ecarts["outils_identiques"], 1)
        c = cl.Constats()
        cl.controler_outils(b"\xff{", banc, c)
        self.assertEqual(c.ecarts["outils_identiques"], 1)

    def test_verrou_deux_etapes(self):
        """(Sol, 4e relecture) une étape qui tient le verrou de la sortie arrête la seconde (code 3), sans rien écrire."""
        import fcntl
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, ".verrou"), "w") as v:
                fcntl.flock(v, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(cl.main(["porte", "--sortie", d]), 3)
                self.assertEqual(sorted(os.listdir(d)), [".verrou"])

    def test_exclusions_non_epinglees(self):
        """(22/11) une liste d'exclusions autre que celle épinglée ferme la porte."""
        p, c, r = self.complet()
        p["exclusions_sha256"] = "0" * 64
        self.assertFalse(self.juger(p, c, r))

    def test_appliquer_exclusions(self):
        recs = [{"id": i} for i in ("a#1", "b#2", "c#3")]
        o = b"# commentaire\nb#2 affirmation_inventee\n"
        h = hashlib.sha256(o).hexdigest()
        c = cl.Constats()
        g, hh = cl.appliquer_exclusions(recs, o, c, sha_attendue=h, attendues=2)
        self.assertEqual([x["id"] for x in g], ["a#1", "c#3"])
        self.assertEqual(hh, h)
        self.assertEqual(sum(c.ecarts.values()), 0)
        c = cl.Constats()                                   # liste changée, id absent, effectif faux : trois écarts
        cl.appliquer_exclusions(recs, b"z#9 x\n", c, sha_attendue=h, attendues=2)
        self.assertEqual(c.ecarts["exclusions_appliquees"], 3)

    def test_relus_changes(self):
        p, c, r = self.complet()
        self.ecrire("relus.jsonl", [{"id": i, "messages": []} for i in ("a#1", "b#2")])
        self.assertFalse(self.juger(p, c, r))

    def test_cible_retiree(self):
        """(Sol, B2) une cible retirée d'une séquence, n_cibles ajusté : effectifs et structure le voient."""
        p, c, r = self.complet()
        with open(os.path.join(self.d, "corpus.jsonl")) as f:
            seqs = [json.loads(x) for x in f]
        seqs[1]["cibles"], seqs[1]["n_cibles"] = seqs[1]["cibles"][1:], 2
        self.ecrire("corpus.jsonl", seqs)
        c["corpus_sha256"] = cl.empreinte_fichier(os.path.join(self.d, "corpus.jsonl"))
        self.assertFalse(self.juger(p, c, r))

    def test_compteurs_nuls(self):
        """(Sol, B2) cibles=0, séquences=0 avec des constats verts : refusé."""
        p, c, r = self.complet()
        c.update(cibles=0, sequences=0, jetons_cibles=0)
        self.assertFalse(self.juger(p, c, r))

    def test_controle_jamais_vu(self):
        p, c, r = self.complet()
        c["constats"]["contexte_servi"]["vus"] = 0
        self.assertFalse(self.juger(p, c, r))
        del c["constats"]["contexte_servi"]
        self.assertFalse(self.juger(p, c, r))

    def test_un_ecart(self):
        p, c, r = self.complet()
        r["constats"]["rejeu_verdict_identique"]["ecarts"] = 1
        self.assertFalse(self.juger(p, c, r))

    def test_controle_inconnu_en_ecart(self):
        p, c, r = self.complet()
        c["constats"]["analyseur_appels_detail"] = {"vus": 1, "ecarts": 1, "exemples": []}
        self.assertFalse(self.juger(p, c, r))

    def test_effectifs(self):
        p, c, r = self.complet()
        r["reussies"] = self.N - 1
        self.assertFalse(self.juger(p, c, r))
        p, c, r = self.complet()
        c["limite"] = 20
        self.assertFalse(self.juger(p, c, r))
        p, c, r = self.complet()
        c["longueur_max"] = cl.LONGUEUR_MAX + 1
        self.assertFalse(self.juger(p, c, r))
        self.assertFalse(self.juger(None, c, r))


@unittest.skipUnless((cl.EXPORT / "donnees.jsonl").exists() and cl.JOURNAL.exists(), "export du 17/11 absent du disque")
class TestRejeuABlanc(unittest.TestCase):
    """Le rejeu à blanc sur une vraie conversation parfaite : témoin, puis une corruption par cas."""

    @classmethod
    def setUpClass(cls):
        cls.garde = os.environ.get("BANQUE_VARIANTE")
        cl.variante_de_la_seance(cl.JOURNAL)
        with open(cl.EXPORT / "donnees.jsonl", encoding="utf-8") as f:
            for ligne in f:
                r = json.loads(ligne)
                appels = [tc for m in r["messages"] for tc in m.get("tool_calls") or []]
                if len(appels) >= 4 and any(tc["function"]["name"] not in ("verifier_identite", "consulter_client")
                                            for tc in appels):
                    cls.rec = dict(r, messages=cl.separer_session(r["messages"]))
                    break

    @classmethod
    def tearDownClass(cls):
        if cls.garde is None:
            os.environ.pop("BANQUE_VARIANTE", None)
        else:
            os.environ["BANQUE_VARIANTE"] = cls.garde

    def systeme(self, decalage=0, consignes_export=False):
        """systemes_servis sur une vraie conversation, avec un journal réduit à ses appels (tokens_entree décalés)."""
        import tempfile
        from outils import distillation_donnees as dd
        with open(cl.EXPORT / "donnees.jsonl", encoding="utf-8") as f:
            r = json.loads(f.readline())
        lignes = [a for a in cl.lire_jsonl(cl.JOURNAL) if a.get("type") == "appel" and a.get("conv") == r["id"]]
        for a in lignes:
            a["tokens_entree"] += decalage
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as j:
            for a in lignes:
                j.write(json.dumps(a) + "\n")
        banc = dd.BancLocal()
        c = cl.Constats()
        try:
            if consignes_export:
                garde = os.environ["BANQUE_VARIANTE"]
                os.environ["BANQUE_VARIANTE"] = "aucune"
            out = cl.systemes_servis([r], banc, j.name, c)
        finally:
            if consignes_export:
                os.environ["BANQUE_VARIANTE"] = garde
            os.unlink(j.name)
        return out, {k for k, v in c.resume().items() if v["ecarts"]}

    def test_systeme_servi(self):
        out, e = self.systeme()
        self.assertEqual(e, set())
        from mcp_banque.banque.agent import CONSIGNE_PARALLELE, CONSIGNE_RIGUEUR
        self.assertIn(CONSIGNE_PARALLELE, out[0]["messages"][0]["content"])
        self.assertIn(CONSIGNE_RIGUEUR, out[0]["messages"][0]["content"])

    def test_systeme_de_l_export_refuse(self):
        """Les consignes sans variante (le système de l'export du 17/11) : 224 jetons Gemma de moins que reçus."""
        self.assertIn("prompt_31b_jetons", self.systeme(consignes_export=True)[1])

    def test_jetons_recus_differents(self):
        self.assertIn("prompt_31b_jetons", self.systeme(decalage=1)[1])

    def relus(self):
        m, _ = cl.normaliser_assistant(copy.deepcopy(self.rec["messages"]))
        return {"id": self.rec["id"], "messages": m}

    def jouer(self, rel):
        c = cl.Constats()
        ok = cl.rejouer_conversation(self.rec, rel, c)
        return ok, {k for k, v in c.resume().items() if v["ecarts"]}

    def appels(self, rel):
        return [tc for m in rel["messages"] if m["role"] == "assistant" for tc in m.get("tool_calls") or []]

    def test_temoin(self):
        self.assertEqual(self.jouer(self.relus()), (True, set()))

    def test_argument_change(self):
        rel = self.relus()
        tc = next(t for t in self.appels(rel) if t["function"]["name"] == "verifier_identite")
        a = json.loads(tc["function"]["arguments"])
        a["client_id"] = "0" + str(a["client_id"])
        tc["function"]["arguments"] = json.dumps(a)
        ok, e = self.jouer(rel)
        self.assertFalse(ok)
        self.assertTrue({"rejeu_memes_appels", "rejeu_relu_parfait", "rejeu_verdict_identique"} <= e)

    def test_type_change(self):
        """Un identifiant devenu entier : l'outil peut l'accepter, le rejeu différentiel le voit quand même."""
        rel = self.relus()
        tc = self.appels(rel)[0]
        a = json.loads(tc["function"]["arguments"])
        k = next(k for k, v in a.items() if isinstance(v, str) and v.isdigit())
        a[k] = int(a[k])
        tc["function"]["arguments"] = json.dumps(a)
        self.assertIn("rejeu_memes_appels", self.jouer(rel)[1])

    def test_appel_perdu(self):
        rel = self.relus()
        m = next(m for m in reversed(rel["messages"]) if m["role"] == "assistant" and m.get("tool_calls"))
        m["tool_calls"] = m["tool_calls"][:-1]
        ok, e = self.jouer(rel)
        self.assertIn("rejeu_memes_appels", e)

    def test_information_due_perdue(self):
        """Le texte final vidé de ses chiffres : informations dues manquantes, verdict changé."""
        rel = self.relus()
        for m in rel["messages"]:
            if m["role"] == "assistant" and m.get("content"):
                m["content"] = "D'accord."
        ok, e = self.jouer(rel)
        self.assertFalse(ok)
        self.assertIn("rejeu_verdict_identique", e)

    def test_resultat_relu_remplace(self):
        """(Sol, démontré) un résultat d'outil relu remplacé par « RETOUR FAUX » doit se voir."""
        rel = self.relus()
        next(m for m in rel["messages"] if m["role"] == "tool")["content"] = "RETOUR FAUX"
        ok, e = self.jouer(rel)
        self.assertIn("rejeu_contenus", e)
        self.assertFalse(ok)                  # (Sol, 2e relecture) la conversation n'est plus comptée réussie

    def test_message_client_ajoute(self):
        rel = self.relus()
        rel["messages"].append({"role": "user", "content": "et encore ?"})
        self.assertIn("rejeu_longueurs", self.jouer(rel)[1])

    def test_booleen_enregistre_devenu_entier(self):
        """(Sol, démontré) true devenu 1 dans un résultat enregistré : égalité stricte des types."""
        rec = copy.deepcopy(self.rec)
        t = next(m for m in rec["messages"] if m["role"] == "tool" and "true" in m["content"])
        t["content"] = t["content"].replace("true", "1", 1)
        garde, self.rec = self.rec, rec
        try:
            e = self.jouer(self.relus())[1]
        finally:
            self.rec = garde
        self.assertIn("rejeu_reponses_enregistrees", e)

    # ── le vrai client du banc (charge.agent.jouer_tour, préparation LFM2, chaînage) rejoue la conversation
    def client(self, rel, preparer_client=None):
        import asyncio
        c = cl.Constats()
        src = next(r for r in cl.lire_jsonl(cl.SORTIE / "source.jsonl") if r["id"] == self.rec["id"]) \
            if (cl.SORTIE / "source.jsonl").exists() else None
        if src is None:
            self.skipTest("source.jsonl absent (étape provenance)")
        outils = json.load(open(cl.EXPORT / "outils.json", encoding="utf-8"))
        asyncio.run(cl._client_conversation(src["messages"], rel, c, self.rec["id"], outils, preparer_client))
        return {k for k, v in c.resume().items() if v["ecarts"]}

    def relus_client(self):
        """Les relus comme la construction les écrit : appels générés renommés relu_*, enchaînés gardés."""
        from charge.lfm2 import preparer
        src = next(r for r in cl.lire_jsonl(cl.SORTIE / "source.jsonl") if r["id"] == self.rec["id"])
        texte = next(t for t in cl.lire_jsonl(cl.TEXTES) if t["conv"] == self.rec["id"])
        org = [[]] + cl.origines(texte["messages"])
        msgs, org, _ = cl.messages_lfm2(src["messages"], org)
        for i, (m, o) in enumerate(zip(msgs, org)):
            for q, (tc, g) in enumerate(zip(m.get("tool_calls") or [], o)):
                if g:
                    tc["id"] = f"relu_{i}_{q}"
        self.assertEqual(msgs[0], preparer(src["messages"])[0])
        return msgs

    def test_client_temoin(self):
        self.assertEqual(self.client(self.relus_client()), set())

    def test_client_appel_change(self):
        rel = self.relus_client()
        tc = next(t for m in rel if m["role"] == "assistant" for t in m.get("tool_calls") or [] if t["id"].startswith("relu_"))
        a = json.loads(tc["function"]["arguments"])
        a[next(iter(a))] = "autre"
        tc["function"]["arguments"] = json.dumps(a)
        self.assertIn("client_appels_source", self.client(rel))

    def test_client_preparation_differente(self):
        """Le client sans la préparation de LFM2 (historique brut) n'envoie pas les prompts du corpus."""
        e = self.client(self.relus_client(), preparer_client=lambda m: json.loads(json.dumps(m)))
        self.assertTrue({"client_requetes", "client_historique"} <= e)

    def test_reponse_enregistree_differente(self):
        rec = copy.deepcopy(self.rec)
        t = next(m for m in rec["messages"] if m["role"] == "tool")
        t["content"] = json.dumps({"autre": True})
        garde, self.rec = self.rec, rec
        try:
            e = self.jouer(self.relus())[1]
        finally:
            self.rec = garde
        self.assertIn("rejeu_reponses_enregistrees", e)


if __name__ == "__main__":
    unittest.main()
