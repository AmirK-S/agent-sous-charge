"""Tests à sec du rejeu forcé (bibliothèque standard seulement), sur le faux moteur.

Lancer : python3 -m unittest outils/test_rejeu_force.py -v

Ce qu'ils montrent : la règle accepte un candidat qui ne diffère de la base que par un bruit de même taille que le
bruit de la base, et rejette un vrai écart ; la lecture du format d'E2 refuse les fichiers mal formés ; une trace
non suivie est comptée à part, pas mélangée aux mesures.
"""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rejeu_force as rf  # noqa: E402


def faux_fichier(dossier, n_conv=40, n_appels=3, n_tokens=30, trou=False):
    chemin = pathlib.Path(dossier) / "conversations.jsonl"
    lignes = [dict(type="entete", modele="faux", revision="0", vllm="0.32.0", service=[], partie="dev")]
    for c in range(n_conv):
        for k in range(n_appels):
            if trou and c == 0 and k == 1:
                continue
            lignes.append(dict(type="appel", conv=f"S{c:03d}#1", appel=k, tour=k, rang=0,
                               prompt_token_ids=list(range(100 + k * 7)),
                               token_ids=[(c * 31 + k * 7 + p * 13) % 64 for p in range(n_tokens)],
                               fin_raison="stop"))
    chemin.write_text("\n".join(json.dumps(l) for l in lignes) + "\n", encoding="utf-8")
    return chemin


class A_Format(unittest.TestCase):
    def test_lecture_et_vagues(self):
        with tempfile.TemporaryDirectory() as d:
            entete, appels = rf.lire_appels(faux_fichier(d))
            self.assertEqual(entete["modele"], "faux")
            self.assertEqual(len(appels), 120)
            v = rf.vagues(appels)
            self.assertEqual([len(x) for x in v], [40, 40, 40])
            self.assertTrue(all(a.appel == k for k, x in enumerate(v) for a in x))
            self.assertEqual(len(rf.lire_appels(faux_fichier(d), n_conv=5)[1]), 15)

    def test_refus(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                rf.lire_appels(faux_fichier(d, trou=True))          # appels non consécutifs
            p = pathlib.Path(d) / "sans-entete.jsonl"
            p.write_text(json.dumps(dict(type="appel", conv="x", appel=0, prompt_token_ids=[1], token_ids=[2])))
            with self.assertRaises(ValueError):
                rf.lire_appels(p)

    def test_configs(self):
        for nom, c in rf.CONFIGS.items():
            self.assertTrue(c["enable_trace_replay"], nom)
            self.assertEqual(c["attention_config"]["flash_attn_max_num_splits_for_cuda_graph"], 1, nom)
        self.assertEqual(rf.CONFIGS["fp8"]["kv_cache_dtype"], "fp8")
        self.assertNotIn("kv_cache_dtype", rf.CONFIGS["base"])
        self.assertEqual(rf.CONFIGS["base-decoupe"]["max_num_batched_tokens"], 8192)
        self.assertEqual(rf.CONFIGS["int4"]["kv_cache_dtype"], "int4_per_token_head")
        self.assertEqual(rf.CONFIGS["nvfp4"]["attention_config"]["backend"], "FLASHINFER")
        self.assertEqual(rf.CONFIGS["nvfp4"]["attention_config"]["flash_attn_max_num_splits_for_cuda_graph"], 1)
        self.assertNotIn("quantization", rf.CONFIGS["qat-w4a16"])
        self.assertEqual(rf.CONFIGS["qat-w4a16"]["revision"][:7], "52f3f65")


class B_Mesures(unittest.TestCase):
    def test_kl(self):
        p = [(1, -0.1), (2, -2.5), (3, -4.0)]
        self.assertAlmostEqual(rf.kl(p, p), 0.0, places=12)
        q = [(1, -0.2), (2, -2.0), (4, -3.0)]                    # tops différents : la KL reste définie
        self.assertGreater(rf.kl(p, q), 0.0)
        self.assertTrue(rf.kl(p, q) < 1.0)

    def test_trace_perdue_comptee_a_part(self):
        with tempfile.TemporaryDirectory() as d:
            _, appels = rf.lire_appels(faux_fichier(d, n_conv=5))
            a = rf.rejouer(rf.FauxMoteur(graine=1), appels, 32)
            b = rf.rejouer(rf.FauxMoteur(graine=2, perdre_trace=True), appels, 32)
            c = rf.comparer(a, b)
            self.assertEqual(c.traces_perdues, 15)
            self.assertEqual(sum(1 for _ in c.tokens()), 0)

    def test_ecriture_relecture(self):
        with tempfile.TemporaryDirectory() as d:
            _, appels = rf.lire_appels(faux_fichier(d, n_conv=4))
            s = pathlib.Path(d) / "base.jsonl"
            rf.rejouer(rf.FauxMoteur(graine=1), appels, 2, sortie=s)
            tete, lignes = rf.lire_rejeu(s)
            self.assertEqual(tete["lot"], 2)
            self.assertEqual(len(lignes), 12)
            self.assertTrue(all(l["egal_trace"] and l["n"] == 30 for l in lignes.values()))


class C_Regle(unittest.TestCase):
    """La base et ses trois bruits ont un bruit de calcul de 0,01 sur les logits ; les candidats varient."""

    @classmethod
    def setUpClass(cls):
        cls.dossier = tempfile.TemporaryDirectory()
        _, appels = rf.lire_appels(faux_fichier(cls.dossier.name))
        _, cinquante = rf.lire_appels(faux_fichier(cls.dossier.name), n_conv=20)
        r = lambda m, lot=32, ap=appels: rf.rejouer(m, ap, lot)
        cls.base = r(rf.FauxMoteur(graine=1))
        cls.bruits = [r(rf.FauxMoteur(graine=2)),                    # deux passages
                      r(rf.FauxMoteur(graine=3), lot=1, ap=cinquante),  # lot de 1, sur moins de conversations
                      r(rf.FauxMoteur(graine=4))]                    # autre découpage
        cls.r = staticmethod(r)

    @classmethod
    def tearDownClass(cls):
        cls.dossier.cleanup()

    def juger(self, moteur):
        return rf.juger(self.base, self.r(moteur), self.bruits, B=200, graine=7)

    def test_le_bruit_passe(self):
        v = self.juger(rf.FauxMoteur(graine=5))
        self.assertEqual(v["verdict"], "équivalent", v["statistiques"])
        self.assertFalse(v["desaccords_francs"]["alerte"])

    def test_un_vrai_ecart_est_rejete(self):
        v = self.juger(rf.FauxMoteur(graine=5, ecart=0.05))           # 5 fois le bruit
        self.assertEqual(v["verdict"], "écart", v["statistiques"])
        self.assertGreater(v["statistiques"]["kl_moyenne"]["r05"], rf.FACTEUR)

    def test_un_gros_ecart_change_des_choix_francs(self):
        v = self.juger(rf.FauxMoteur(graine=5, ecart=1.0))
        self.assertEqual(v["verdict"], "écart")
        self.assertTrue(v["desaccords_francs"]["alerte"])
        self.assertGreater(v["extremes"][0]["kl"], v["statistiques"]["kl_p99"]["seuil"])

    def test_entre_les_deux_on_ne_tranche_pas_a_tort(self):
        """Un bruit un peu plus fort (×1,3) ne doit jamais être déclaré « écart »."""
        v = self.juger(rf.FauxMoteur(graine=5, bruit=0.013))
        self.assertIn(v["verdict"], ("équivalent", "indécis"), v["statistiques"])

    def test_il_faut_un_bruit(self):
        with self.assertRaises(ValueError):
            rf.juger(self.base, self.base, [])


class D_Accord_glouton(unittest.TestCase):
    """Le MTP refuse le rejeu forcé : on rejoue ses tokens sous la référence, et on lit la marge au premier désaccord."""

    def preparer(self, d, tricher):
        ech = 3.0 if tricher else 0.3       # quasi-égalités nombreuses quand les logits sont serrés
        m = rf.FauxMoteur(bruit=0.0, echelle=ech)
        enr = pathlib.Path(d) / "enr.jsonl"
        lignes, ref, cand, quasi = [dict(type="entete", modele="faux")], [], [], 0
        for c in range(30):
            conv = f"C{c:02d}#1"
            lp = [m._logprobs(conv, 0, pos) for pos in range(20)]
            glouton = [max(range(64), key=lambda t: v[t]) for v in lp]
            second = [sorted(range(64), key=lambda t: -v[t])[1] for v in lp]
            ecart = [v[g] - v[s2] for v, g, s2 in zip(lp, glouton, second)]
            autre = list(glouton)
            pos = min(range(20), key=lambda k: ecart[k]) if not tricher else max(range(20), key=lambda k: ecart[k])
            if c % 3:                      # deux appels sur trois divergent
                autre[pos] = second[pos]
                quasi += ecart[pos] < 0.1
            lignes.append(dict(type="appel", conv=conv, appel=0, tour=0, rang=0, prompt_token_ids=[1, 2, 3],
                               token_ids=glouton))
            ref.append(dict(i=c, conv=conv, token_ids=glouton))
            cand.append(dict(i=c, conv=conv, token_ids=autre))
        enr.write_text("\n".join(json.dumps(x) for x in lignes) + "\n")
        fr, fc = pathlib.Path(d) / "ref.jsonl", pathlib.Path(d) / "cand.jsonl"
        fr.write_text("\n".join(json.dumps(x) for x in ref) + "\n")
        fc.write_text("\n".join(json.dumps(x) for x in cand) + "\n")
        entree = pathlib.Path(d) / "entree.jsonl"
        self.assertEqual(rf.vers_rejeu(enr, fc, entree), 30)
        _, appels = rf.lire_appels(entree)
        sortie = pathlib.Path(d) / "rejeu.jsonl"
        rf.rejouer(rf.FauxMoteur(bruit=0.001, graine=9, echelle=ech), appels, 8, sortie=sortie)
        return rf.marges(sortie, fr, fc), quasi

    def test_arrondis(self):
        with tempfile.TemporaryDirectory() as d:
            v, quasi = self.preparer(d, tricher=False)
            self.assertEqual(v["desaccords"], 20)
            self.assertEqual(v["identiques"], 10)
            self.assertEqual(v["francs"], 0)
            self.assertLess(v["marge_mediane"], 0.1)
            self.assertEqual(v["verdict"], "arrondis")

    def test_defaut(self):
        with tempfile.TemporaryDirectory() as d:
            v, _ = self.preparer(d, tricher=True)
            self.assertGreater(v["francs"], 10)
            self.assertEqual(v["verdict"], "à examiner")

    def test_config_par_chemin_absent(self):
        self.assertEqual(rf.resoudre_config("outils/rejeu/fp8.json"), "fp8")
        self.assertEqual(rf.resoudre_config("outils/rejeu/base-8192.json"), "base-decoupe")
        with self.assertRaises(ValueError):
            rf.resoudre_config("outils/rejeu/inconnue.json")


class E_Bras_de_reference(unittest.TestCase):
    @unittest.skipUnless((pathlib.Path.home() / ".cache/agent-sous-charge/seances/marches4-h100-20261110-0400/rejeu/ref-sur-mtp.jsonl").exists(),
                         "données de la séance absentes")
    def test_mtp_du_10_11(self):
        S = pathlib.Path.home() / ".cache/agent-sous-charge/seances/marches4-h100-20261110-0400"
        v = rf.marges(S / "rejeu/ref-sur-mtp.jsonl", S / "m1-moteur/accord.jsonl", S / "m2-mtp/accord.jsonl")
        self.assertEqual((v["desaccords"], v["francs"], v["francs_ref"]), (111, 7, 6))
        self.assertEqual(v["verdict"], "comme la référence")


if __name__ == "__main__":
    unittest.main()
