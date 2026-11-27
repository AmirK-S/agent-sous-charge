"""Les règles de la séance « LFM2 gardé » du 23/11 (charge/lfm2_gardee.py ; règle : banc/regle-lecture-lfm2-gardee-23-11.md)."""
import filecmp
import hashlib
import json
import os
import tempfile
import unittest

from charge import lfm2_gardee as lg

REF_Q = os.path.join(lg.CACHE, "seances", "sft-lfm2-v3-20261122-2204.finale", "seance", "atelier", "qualite", "fed8102efe188ce8")
FUSION_E5_FICHIER = os.path.join(lg.CACHE, "seances", "sft-lfm2-v3-20261122-2204.finale", "seance", "atelier", "sft", "fusion-e5.json")
REF_LA = os.path.exists(os.path.join(REF_Q, "textes.jsonl")) and os.path.exists(lg.VERDICTS_REF) and os.path.exists(lg.FAUTES_REF)


def ecrire(chemin, lignes):
    with open(chemin, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")


def faux_calme(d, ids, envoi=True, actions=True, resultats=None, entete=True, partie="dev", graine="2026"):
    os.makedirs(d, exist_ok=True)
    j = []
    if entete:
        t = {"type": "seance", "t": 0.0, "config": {"partie": partie, "graine": graine}}
        if envoi is not None:
            t["controle_envoi"] = envoi
        if actions is not None:
            t["controle_actions"] = actions
        j.append(t)
    res = resultats or {}
    for k, i in enumerate(ids):
        j.append({"type": "conversation", "numero": k, "conv": i, "resultat": res.get(i, "finie"), "reussie": True})
    ecrire(os.path.join(d, "journal.jsonl"), j)
    ecrire(os.path.join(d, "textes.jsonl"), [{"numero": k, "conv": i, "tache": i.split("#")[0], "resultat": res.get(i, "finie"),
                                              "reussie": True, "messages": []} for k, i in enumerate(ids)])


class TestAdaptateur(unittest.TestCase):
    def faux(self, d, **chg):
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "adaptateur.safetensors"), "wb").write(b"poids")
        m = dict(lg.ADAPTATEUR_E5_CHAMPS, cibles=["model.layers.0.conv.in_proj"], **chg)
        json.dump(m, open(os.path.join(d, "adaptateur.json"), "w"))
        return hashlib.sha256(b"poids").hexdigest()

    def test_conforme_et_refus(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.faux(d)
            self.assertTrue(lg.verifier_adaptateur(d, h)["ok"])
            r = lg.verifier_adaptateur(d)            # le sha256 épinglé : d'autres poids sont refusés
            self.assertFalse(r["ok"]); self.assertIn("sha256", r["raisons"][0])
        for chg in ({"epoque": 4}, {"partiel": True}, {"epoques_faites": 4.2}, {"corpus_sha256": "0" * 64}, {"pas": 1000}):
            with tempfile.TemporaryDirectory() as d:
                h = self.faux(d, **chg)
                self.assertFalse(lg.verifier_adaptateur(d, h)["ok"], chg)

    def test_absent(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(lg.verifier_adaptateur(d)["ok"])

    @unittest.skipUnless(os.path.exists(os.path.join(lg.ARCHIVE_E5, "adaptateur.safetensors")), "archive de la location 3 absente")
    def test_archive_reelle(self):
        r = lg.verifier_adaptateur(lg.ARCHIVE_E5)
        self.assertTrue(r["ok"], r)
        self.assertEqual(lg.sha(os.path.join(lg.ARCHIVE_E5, "adaptateur.json")), lg.ADAPTATEUR_E5_JSON_SHA256)


class TestFusion(unittest.TestCase):
    def test_ecarts(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "fusion.json")
            json.dump({"poids_modifies": 66, "delta_relatif_resume": {"min": 0.007855, "median": 0.016638, "max": 0.045955}}, open(f, "w"))
            self.assertTrue(lg.verifier_fusion(f)["ok"])
            json.dump({"poids_modifies": 66, "delta_relatif_resume": {"min": 0.007855, "median": 0.0167, "max": 0.045955}}, open(f, "w"))
            self.assertFalse(lg.verifier_fusion(f)["ok"])
            json.dump({"simule": True}, open(f, "w"))
            self.assertFalse(lg.verifier_fusion(f)["ok"])

    @unittest.skipUnless(os.path.exists(FUSION_E5_FICHIER), "archive de la location 3 absente")
    def test_fusion_reelle(self):
        self.assertTrue(lg.verifier_fusion(FUSION_E5_FICHIER)["ok"])


class TestPassagesEtCalme(unittest.TestCase):
    def test_passages(self):
        ids = lg.passages()
        self.assertEqual(len(ids), 360); self.assertEqual(len(set(ids)), 360)
        self.assertEqual(lg.sha(lg.PASSAGES), lg.PASSAGES_SHA256)

    def test_calme_complet_et_incomplet(self):
        ids = lg.passages()
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids[:6])
            self.assertTrue(lg.etat_calme(d, 6)["complet"])
            self.assertFalse(lg.etat_calme(d, 7)["complet"])          # un passage attendu absent
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids[1:7])                                    # pas les 6 PREMIERS de la graine
            self.assertFalse(lg.etat_calme(d, 6)["complet"])
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids[:6], graine="7")
            self.assertIn("graine", lg.etat_calme(d, 6)["raison"])
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids, resultats={i: "instrument" for i in ids[:19]})   # 19 tombées pour le robot > 18
            r = lg.etat_calme(d, 360)
            self.assertFalse(r["complet"]); self.assertEqual(r["tombees"], 19)
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids, resultats={i: "instrument" for i in ids[:18]})
            self.assertTrue(lg.etat_calme(d, 360)["complet"])


class TestControles(unittest.TestCase):
    def test_preuve_par_l_entete(self):
        ids = lg.passages()[:2]
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids, True, True)
            self.assertTrue(lg.controles(d, True, True)["ok"])
            self.assertFalse(lg.controles(d, True, False)["ok"])
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids, True, False)
            self.assertTrue(lg.controles(d, True, False)["ok"])
            self.assertFalse(lg.controles(d, True, True)["ok"])
        with tempfile.TemporaryDirectory() as d:     # code ancien : le champ absent n'est jamais « faux par défaut »
            faux_calme(d, ids, True, None)
            r = lg.controles(d, True, False)
            self.assertFalse(r["ok"]); self.assertIn("controle_actions", r["raison"])
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids, entete=False)
            self.assertFalse(lg.controles(d, True, True)["ok"])
        with tempfile.TemporaryDirectory() as d:     # 1 n'est pas True
            faux_calme(d, ids, 1, 1)
            self.assertFalse(lg.controles(d, True, True)["ok"])

    def test_bilan(self):
        ids = lg.passages()[:3]
        with tempfile.TemporaryDirectory() as d:
            faux_calme(d, ids)
            with open(os.path.join(d, "journal.jsonl"), "a") as f:
                f.write(json.dumps({"type": "controle_actions", "conv": ids[0], "regle": "hausse_plafond_interdite", "issue": "regenere_ok"}) + "\n")
                f.write(json.dumps({"type": "controle_actions", "conv": ids[1], "regle": "hausse_plafond_interdite", "issue": "phrase_sure"}) + "\n")
                f.write(json.dumps({"type": "controle_envoi", "conv": ids[1], "issue": "regenere_ok"}) + "\n")
            b = lg.bilan_controles(d)
            self.assertEqual(b["controle_actions"]["declenchements"], 2)
            self.assertEqual(b["controle_actions"]["regles"], {"hausse_plafond_interdite": 2})
            self.assertEqual(b["controle_actions"]["issues"], {"regenere_ok": 1, "phrase_sure": 1})
            self.assertEqual(b["controle_envoi"]["conversations"], 1)


class TestRegle(unittest.TestCase):
    def test_comparer_reproduit_la_reference(self):
        # 300 paires concordantes (6 propres des deux côtés + ...), 25 LFM2 seul, 35 26B seul : 306 contre 316
        ids = [f"t#{k}" for k in range(360)]
        a, b = {}, {}
        for k, i in enumerate(ids):
            if k < 281:
                a[i] = b[i] = (True, False)
            elif k < 306:
                a[i], b[i] = (True, False), (False, False)
            elif k < 341:
                a[i], b[i] = (False, False), (True, False)
            else:
                a[i] = b[i] = (False, False)
        r = lg.comparer(a, b, ids)
        self.assertEqual((r["a"], r["b"], r["a_seul"], r["b_seul"]), (306, 316, 25, 35))
        self.assertAlmostEqual(r["difference_points"], -2.78, places=2)
        self.assertAlmostEqual(r["borne_basse_95_points"], -6.31, places=2)

    def test_paire_tombee_sort_pour_les_deux(self):
        ids = ["a#1", "b#1", "c#1"]
        a = {"a#1": (True, False), "b#1": (False, True), "c#1": (True, False)}
        b = {i: (True, False) for i in ids}
        self.assertEqual(lg.comparer(a, b, ids)["paires"], 2)

    @unittest.skipUnless(REF_LA, "référence du 22/11 absente")
    def test_juger_reproduit_le_verdict_du_23_11(self):
        r = lg.juger(os.path.join(REF_Q, "textes.jsonl"), lg.FAUTES_REF, "v3e5", controles_attendus=None, relecture_stricte=False)
        c = r["contre_26b"]
        self.assertEqual((c["a"], c["b"], c["paires"]), (306, 316, 360))
        self.assertEqual(c["borne_basse_95_points"], -6.31)
        self.assertEqual(r["verdict"], "inconcluant")
        self.assertEqual(r["descriptif"]["contre_lfm2_sans_controle"]["difference_points"], 0.0)

    @unittest.skipUnless(REF_LA, "référence du 22/11 absente")
    def test_juger_invalide(self):
        t = os.path.join(REF_Q, "textes.jsonl")
        # les contrôles exigés mais absents de l'en-tête (le calme du 22/11 est sans contrôle)
        r = lg.juger(t, lg.FAUTES_REF, "v3e5")
        self.assertEqual(r["verdict"], "invalide"); self.assertTrue(any("contrôles" in x for x in r["raisons"]))
        with tempfile.TemporaryDirectory() as d:     # une relecture qui n'a pas lu les 360
            f = os.path.join(d, "f.json")
            json.dump({"x": {"conversations": 330, "confirmees_conv": []}}, open(f, "w"))
            r = lg.juger(t, f, "x", controles_attendus=None, relecture_stricte=False)
            self.assertEqual(r["verdict"], "invalide"); self.assertTrue(any("relecture" in x for x in r["raisons"]))

    @unittest.skipUnless(REF_LA, "référence du 22/11 absente")
    def test_juger_non_inferieur(self):
        # sans aucune faute confirmée, le correcteur seul : 324 propres contre 316 → non inférieur (la règle sait conclure)
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "f.json")
            json.dump({"x": relecture_complete()}, open(f, "w"))
            lg.lots(os.path.join(REF_Q, "textes.jsonl"), "x", d)
            r = lg.juger(os.path.join(REF_Q, "textes.jsonl"), f, "x", controles_attendus=None, dossier_lots=d)
            self.assertEqual(r["contre_26b"]["a"], 324)
            self.assertEqual(r["verdict"], "non inférieur", r["raisons"])

    @unittest.skipUnless(REF_LA, "référence du 22/11 absente")
    def test_relecture_stricte(self):
        # (Sol, 23/11, P0) une relecture incomplète ou douteuse ne donne jamais de verdict
        t = os.path.join(REF_Q, "textes.jsonl")
        ids = lg.passages()
        cas = {"doublon": dict(ids_lus=ids[:359] + ids[:1]), "absent": dict(ids_lus=ids[:359]),
               "ids_lus manquant": dict(ids_lus=None), "lot en échec": dict(lots_en_echec=["x-003:contradicteur"]),
               "faute sans jugement": dict(fautes_sans_jugement=1), "contradicteur": dict(modele_contradicteur=None),
               "jugement hors clé": dict(jugements_hors_cle=1), "jugement discordant": dict(jugements_discordants=1),
               "compteur hors clé absent": dict(jugements_hors_cle=None), "compteur discordant absent": dict(jugements_discordants=None),
               "ids par lot absents": dict(ids_par_lot=None)}
        # (Sol, passe 5) deux identifiants échangés entre deux lots : les 360 restent présents une fois chacun
        echange = dict(relecture_complete()["ids_par_lot"])
        a0, a1 = list(echange["x-000"]), list(echange["x-001"])
        a0[0], a1[0] = a1[0], a0[0]
        echange["x-000"], echange["x-001"] = a0, a1
        cas["identifiants échangés entre lots"] = dict(ids_par_lot=echange)
        for nom, chg in list(cas.items()) + [("fichier de lot périmé", "perime")]:
            with tempfile.TemporaryDirectory() as d:
                f = os.path.join(d, "f.json")
                rel = relecture_complete()
                if chg != "perime":
                    rel.update(chg)
                for k_ in [k for k, x in rel.items() if x is None]:
                    del rel[k_]
                json.dump({"x": rel}, open(f, "w"))
                lg.lots(t, "x", d)
                if chg == "perime":
                    with open(os.path.join(d, "lots", "x-005.txt"), "a") as o:
                        o.write("ajout\n")
                r = lg.juger(t, f, "x", controles_attendus=None, dossier_lots=d)
                self.assertEqual(r["verdict"], "invalide", nom)
                self.assertTrue(r["raisons"] and all("relecture" in x for x in r["raisons"]), (nom, r["raisons"]))

    @unittest.skipUnless(REF_LA, "référence du 22/11 absente")
    def test_moins_de_360_passages(self):
        # (répétition à sec du 23/11) sur 6 passages, la règle ne conclut jamais
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "f.json")
            json.dump({"x": relecture_complete()}, open(f, "w"))
            r = lg.juger(os.path.join(REF_Q, "textes.jsonl"), f, "x", ids=lg.passages()[:6], controles_attendus=None)
            self.assertEqual(r["verdict"], "invalide")

    def test_decision_sur_les_bornes_non_arrondies(self):
        # (Sol, 23/11, P2) la décision ne lit jamais la borne arrondie
        ids = [f"t#{k}" for k in range(360)]
        a = {i: (True, False) for i in ids}
        b = {i: (True, False) for i in ids}
        r = lg.comparer(a, b, ids)
        self.assertIn("_basse", r)
        self.assertNotIn("_basse", {k: v for k, v in r.items() if not k.startswith("_")})


def relecture_complete(**chg):
    par_lot = {n: ids for n, (ids, _) in lg.contenu_des_lots(os.path.join(REF_Q, "textes.jsonl"), "x").items()} if REF_LA else {}
    d = {"conversations": 360, "ids_lus": lg.passages(), "ids_par_lot": par_lot, "confirmees_conv": [], "classes": {}, "fautes": [], "lots": [],
         "lots_en_echec": [], "fautes_soumises": 0, "fautes_sans_jugement": 0, "jugements_hors_cle": 0, "jugements_discordants": 0,
         "modele_lecteur": "sonnet", "modele_contradicteur": "opus"}
    d.update(chg)
    return d


class TestFonctionnement(unittest.TestCase):
    def test_erreurs_internes_refusees(self):
        ids = lg.passages()[:2]
        for ev, attendu in (({"type": "controle_actions", "conv": ids[0], "regle": "erreur_interne", "issue": "erreur"}, 1),
                            ({"type": "controle_envoi", "conv": ids[0], "issue": "erreur", "signaux": []}, 1),
                            ({"type": "controle_envoi", "conv": ids[0], "issue": "erreur", "signaux": [{"type": "x"}]}, 0),
                            ({"type": "controle_actions", "conv": ids[0], "regle": "hausse_plafond_interdite", "issue": "erreur"}, 0),
                            # (Sol, passe 2) le champ explicite de charge/agent.py gagne : exception APRÈS un premier signal
                            ({"type": "controle_actions", "conv": ids[0], "regle": "hausse_plafond_interdite", "issue": "erreur", "erreur_interne": True}, 1),
                            ({"type": "controle_envoi", "conv": ids[0], "issue": "erreur", "signaux": [{"type": "x"}], "erreur_interne": True}, 1),
                            ({"type": "controle_envoi", "conv": ids[0], "issue": "erreur", "signaux": [], "erreur_interne": False}, 0)):
            with tempfile.TemporaryDirectory() as d:
                faux_calme(d, ids)
                with open(os.path.join(d, "journal.jsonl"), "a") as f:
                    f.write(json.dumps(ev) + "\n")
                c = lg.controles(d, True, True)
                self.assertEqual(c["erreurs_internes"]["total"], attendu, ev)
                self.assertEqual(c["ok"], attendu == 0, ev)

    def test_autotest_sans_le_cache_du_mac(self):
        # (Sol, 23/11, P1) sur la machine, ~/.cache/agent-sous-charge/etiquetage-v2/reglement.txt n'existe pas
        from unittest.mock import patch
        from outils import controle_regles as cr
        with patch.object(cr, "REGLEMENT", "/nulle/part/reglement.txt"), patch.object(cr, "_REGLEMENT", None):
            r = lg.autotest()
        self.assertTrue(r["ok"], r)

    def test_autotest_voit_un_controle_casse(self):
        from unittest.mock import patch
        with patch("charge.agent.verifier_actions", side_effect=RuntimeError("cassé")):
            self.assertFalse(lg.autotest()["ok"])
        with patch("charge.agent.verifier_actions", return_value=[]):
            self.assertFalse(lg.autotest()["ok"])
        with patch("outils.audit_semantique_lfm2.auditer", return_value=[]):   # un audit qui ne voit jamais rien
            self.assertFalse(lg.autotest()["ok"])

    def test_agent_marque_l_erreur_interne(self):
        # charge/agent.py écrit erreur_interne=True quand le contrôle lui-même lève, même après un premier signal
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import patch
        from charge.agent import ContexteAgent, jouer_tour
        from charge.tests.test_controle_actions import Banc, appel
        from charge.tests.test_controle_envoi import JournalFaux
        sig = ({"regle": "hausse_plafond_interdite", "detail": "d"}, appel())
        for effets, interne in (([[sig], RuntimeError("règles")], True), ([RuntimeError("règles")], True)):
            banc, j = Banc(), JournalFaux()
            ctx = ContexteAgent(None, "", "", banc, j, lambda: 0, None, controle_actions=True)
            msgs = [{"role": "system", "content": "Règlement."}, {"role": "user", "content": "2000 euros."}]
            rep = [{"role": "assistant", "tool_calls": [appel()]}, {"role": "assistant", "tool_calls": [appel()]}]

            async def modele(*a, **k):
                return rep.pop(0)
            with patch("charge.agent.appeler", modele), patch("charge.agent.verifier_actions", side_effect=effets):
                asyncio.run(jouer_tour(ctx, SimpleNamespace(id="c"), msgs, 1, 0))
            ev = [c for t, c in j.lignes if t == "controle_actions"]
            self.assertEqual([e.get("erreur_interne") for e in ev], [interne], effets)

    @unittest.skipUnless(__import__("shutil").which("node"), "node absent")
    def test_workflow_de_relecture(self):
        # le workflow joué avec de faux lecteurs et contradicteurs : complétude, deux fautes d'un même message, échecs
        import subprocess
        ici = os.path.dirname(os.path.abspath(__file__))
        r = subprocess.run(["node", os.path.join(ici, "relecture_workflow_essai.mjs"),
                            os.path.join(lg.RACINE, "outils", "relecture_lfm2_gardee_workflow.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("OK "), 6, r.stdout)


class TestLots(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(os.path.join(REF_Q, "textes.jsonl")) and os.path.exists(os.path.join(lg.ETIQ, "lots", "v3e5-000.txt")),
                         "référence du 22/11 absente")
    def test_meme_format_que_la_relecture_du_23_11(self):
        with tempfile.TemporaryDirectory() as d:
            noms = lg.lots(os.path.join(REF_Q, "textes.jsonl"), "v3e5", d)
            self.assertEqual(len(noms), 12)
            for n in noms:
                self.assertTrue(filecmp.cmp(os.path.join(d, "lots", n + ".txt"), os.path.join(lg.ETIQ, "lots", n + ".txt"), shallow=False), n)

    def test_jamais_par_dessus(self):
        ids = lg.passages()[:3]
        with tempfile.TemporaryDirectory() as d:
            faux_calme(os.path.join(d, "c"), ids)
            lg.lots(os.path.join(d, "c", "textes.jsonl"), "p", d)
            with self.assertRaises(FileExistsError):
                lg.lots(os.path.join(d, "c", "textes.jsonl"), "p", d)


if __name__ == "__main__":
    unittest.main()
