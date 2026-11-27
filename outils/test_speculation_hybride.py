"""Tests du proposeur par suffixes et de la spéculation hybride (outils/speculation_hybride.py).

  python3 -m unittest outils/test_speculation_hybride.py -v
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import speculation_hybride as sh  # noqa: E402


def modele_jouet(vocab=50, graine=0):
    """Un « modèle » déterministe : le token suivant ne dépend que des 3 derniers (argmax figé)."""
    r = random.Random(graine)
    table = {}

    def argmax(ctx):
        cle = tuple(ctx[-3:])
        if cle not in table:
            table[cle] = r.randrange(vocab)
        return table[cle]
    return argmax


def glouton(argmax, prompt, n):
    ctx, out = list(prompt), []
    for _ in range(n):
        t = argmax(ctx)
        ctx.append(t)
        out.append(t)
    return out


class TestJustesse(unittest.TestCase):
    def test_memes_tokens_quel_que_soit_le_brouillon(self):
        """Le décodage spéculatif glouton rend exactement la sortie du décodage glouton : brouillons faux, justes,
        mélangés, vides, et celui de l'index de suffixes."""
        for g in range(20):
            argmax = modele_jouet(graine=g)
            prompt = [1, 2, 3, 4]
            ref = glouton(argmax, prompt, 200)
            r = random.Random(g)
            brouillons = {
                "faux": lambda ctx: [r.randrange(50) for _ in range(5)],
                "vide": lambda ctx: [],
                "juste": lambda ctx: glouton(argmax, ctx, 6),
                "melange": lambda ctx: glouton(argmax, ctx, 3) + [r.randrange(50)] + glouton(argmax, ctx, 2),
            }
            p = sh.ProposeurSuffixes()
            p.fin_requete(ref, prompt)  # l'index a vu cette sortie : ses brouillons sont souvent justes
            p.debut_requete(prompt)
            brouillons["suffixes"] = lambda ctx: [t for t, _ in p.proposer(8, ctx=ctx)]
            for nom, b in brouillons.items():
                out, pas = sh.decoder_glouton_specule(argmax, prompt, 200, b)
                self.assertEqual(out, ref, nom)
                if nom in ("juste", "suffixes"):
                    self.assertLess(pas, 200, nom)  # et il accélère vraiment


class TestIndex(unittest.TestCase):
    def test_propose_la_suite_vue(self):
        p = sh.ProposeurSuffixes(n_min=3, n_max=6)
        seq = list(range(100, 140))
        p.fin_requete(seq[10:], seq[:10])
        p.debut_requete(seq[:20])
        prop = p.proposer(8)
        self.assertEqual([t for t, _ in prop], seq[20:28])
        self.assertTrue(all(q == 1.0 for _, q in prop))

    def test_seuil_et_ambiguite(self):
        p = sh.ProposeurSuffixes(n_min=3, n_max=3, seuil=0.6)
        p.fin_requete([7], [1, 2, 3])
        p.fin_requete([8], [1, 2, 3])
        p.debut_requete([9, 1, 2, 3])
        self.assertEqual(p.proposer(4), [])  # 50 / 50 sous le seuil de 0,6 : rien

    def test_eviction_rend_la_memoire(self):
        p = sh.ProposeurSuffixes(max_sequences=2)
        for k in range(5):
            p.fin_requete([k * 10 + i for i in range(20)], [999, 998, 997])
        vides = sh.ProposeurSuffixes()
        for k in (3, 4):
            vides.fin_requete([k * 10 + i for i in range(20)], [999, 998, 997])
        self.assertEqual(p.glob.t, vides.glob.t)  # les trois plus anciennes ont été retirées exactement

    def test_attendu(self):
        self.assertAlmostEqual(sh.attendu([(1, 0.5), (2, 0.5)]), 0.75)


@unittest.skipUnless(os.path.exists(sh.ENREGISTREMENT), "enregistrement absent")
class TestEnregistrement(unittest.TestCase):
    """Sur 40 conversations enregistrées : la chaîne bat le MTP seul, l'oracle borne la confiance."""
    @classmethod
    def setUpClass(cls):
        L = sh.charger()
        convs = sorted({l["conv"] for l in L})[:40]
        cls.appels = [l for l in L if l["conv"] in set(convs)]

    def test_ordre_des_politiques(self):
        r = {p: sh.simuler(self.appels, p, k_max=16)["tokens_par_pas"] for p in sh.POLITIQUES}
        self.assertGreater(r["chaine"], r["mtp"])
        self.assertGreaterEqual(r["oracle"], r["confiance"])
        self.assertGreaterEqual(r["oracle"], r["mtp"])


if __name__ == "__main__":
    unittest.main()
