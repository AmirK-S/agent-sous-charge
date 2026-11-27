"""Tests de outils/suffix_par_moteur.py (unittest, bibliothèque standard).

  python3 -m unittest outils/test_suffix_par_moteur.py -v
"""
from __future__ import annotations

import array
import hashlib
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import suffix_par_moteur as spm  # noqa: E402


def occurrences(seqs, s) -> int:
    """Nombre d'occurrences de la chaîne s dans les séquences (référence brute)."""
    n, s = 0, list(s)
    for q in seqs:
        q = list(q)
        for i in range(len(q) - len(s) + 1):
            if q[i:i + len(s)] == s:
                n += 1
    return n


def chaines(arbre, n=0, prefixe=()):
    """Toutes les chaînes de l'arbre avec leur compte (parcours)."""
    for c in arbre.enfants(n):
        s = prefixe + (arbre.jeton(c),)
        yield s, arbre.compte(c)
        yield from chaines(arbre, c, s)


def verifier_ordre(test, arbre, n=0):
    l = list(arbre.enfants(n))
    cs = [arbre.compte(c) for c in l]
    test.assertEqual(cs, sorted(cs, reverse=True))
    test.assertTrue(all(x > 0 for x in cs))
    for c in l:
        verifier_ordre(test, arbre, c)


def deviner_reference(seqs, contexte, max_spec, D, proba_min=0.1, facteur=1.0):
    """Le même algorithme, écrit sur les seuls comptes d'occurrences (sans arbre). Valable sans égalité de comptes
    entre enfants (l'ordre des égalités est celui de l'arbre)."""
    meilleur = ([], 0.0, 0)
    L = len(contexte)
    for m in range(1, L):
        P = tuple(contexte[L - m:])
        if occurrences(seqs, P) == 0:
            break
        mx = min(max_spec, int(m * facteur + 1e-6))
        toks, score, p, s = [], 0.0, 1.0, P
        while len(toks) < mx and len(s) < D:
            suivants = {}
            for q in seqs:
                q = list(q)
                for i in range(len(q) - len(s)):
                    if tuple(q[i:i + len(s)]) == s:
                        suivants[q[i + len(s)]] = suivants.get(q[i + len(s)], 0) + 1
            if not suivants:
                break
            t, c = max(suivants.items(), key=lambda x: x[1])
            p *= c / occurrences(seqs, s)
            if p < proba_min:
                break
            toks.append(t)
            score += p
            s = s + (t,)
        if score >= meilleur[1]:
            meilleur = (toks, score, m)
    return meilleur


class TestArbre(unittest.TestCase):
    def test_comptes_egaux_aux_occurrences(self):
        rng = random.Random(1)
        for essai in range(20):
            D = rng.choice([3, 5, 8])
            seqs = [[rng.randrange(4) for _ in range(rng.randrange(1, 30))] for _ in range(rng.randrange(1, 5))]
            a = spm.ArbreSuffixes(D)
            for s, q in enumerate(seqs):
                # ajout par morceaux, comme add_active_response
                i = 0
                while i < len(q):
                    j = min(len(q), i + rng.randrange(1, 4))
                    a.ajouter(s, q[i:j])
                    i = j
            vus = dict(chaines(a))
            for s, c in vus.items():
                self.assertLessEqual(len(s), D)
                self.assertEqual(c, occurrences(seqs, s), (s, seqs))
            # toute chaîne présente de longueur <= D est dans l'arbre
            for q in seqs:
                for i in range(len(q)):
                    for n in range(1, D + 1):
                        if i + n <= len(q):
                            self.assertIn(tuple(q[i:i + n]), vus)
            verifier_ordre(self, a)
            self.assertEqual(a.compte(0), sum(len(q) for q in seqs))

    def test_retrait_rend_l_arbre_sans_la_sequence(self):
        rng = random.Random(2)
        for essai in range(20):
            D = rng.choice([3, 6])
            seqs = [[rng.randrange(3) for _ in range(rng.randrange(1, 25))] for _ in range(4)]
            a = spm.ArbreSuffixes(D)
            for s, q in enumerate(seqs):
                a.ajouter(s, q)
            ote = rng.randrange(4)
            a.retirer(ote)
            reste = [q for s, q in enumerate(seqs) if s != ote]
            vus = dict(chaines(a))
            for s, c in vus.items():
                self.assertEqual(c, occurrences(reste, s))
            attendus = {tuple(q[i:i + n]) for q in reste for i in range(len(q)) for n in range(1, D + 1)
                        if i + n <= len(q)}
            self.assertEqual(set(vus), attendus)
            verifier_ordre(self, a)

    def test_ordre_des_egalites(self):
        """Deux enfants à égalité : celui qui atteint le compte en premier reste devant (_increment_count : on passe en
        tête du groupe du précédent seulement si l'on dépasse son compte)."""
        a = spm.ArbreSuffixes(4)
        a.ajouter(0, [9, 1])       # 9 -> 1
        a.ajouter(1, [9, 2])       # 9 -> 2, après 1 (nouveau enfant en queue)
        n9 = a.enfant(0, 9)
        self.assertEqual([a.jeton(c) for c in a.enfants(n9)], [1, 2])
        a.ajouter(2, [9, 2])       # 2 passe à 2 : devant
        self.assertEqual([a.jeton(c) for c in a.enfants(n9)], [2, 1])
        a.ajouter(3, [9, 1])       # 1 rejoint 2 à égalité : il passe en tête du groupe (insertion avant la tête)
        self.assertEqual([a.jeton(c) for c in a.enfants(n9)], [1, 2])

    def test_deviner_comme_la_reference(self):
        rng = random.Random(3)
        compares = 0
        for essai in range(300):
            D = rng.choice([6, 8, 12])
            seqs = [[rng.randrange(5) for _ in range(rng.randrange(5, 40))] for _ in range(rng.randrange(1, 4))]
            a = spm.ArbreSuffixes(D)
            for s, q in enumerate(seqs):
                a.ajouter(s, q)
            ctx = seqs[-1][-D:] if rng.random() < 0.5 else [rng.randrange(5) for _ in range(D)]
            k = rng.choice([2, 3, 4, 6])
            # la référence ne sait pas départager les égalités : on ne compare que les cas sans égalité sur le chemin
            ref = deviner_reference(seqs, ctx, k, D)
            if self._egalites(a, ctx, k):
                continue
            got = a.deviner(ctx, k)
            self.assertEqual(got[0], ref[0], (seqs, ctx, k))
            self.assertAlmostEqual(got[1], ref[1], places=9)
            compares += 1
        self.assertGreater(compares, 50)

    @staticmethod
    def _egalites(a, ctx, k) -> bool:
        L = len(ctx)
        for m in range(1, L):
            n = a.correspondre(ctx[L - m:])
            if n is None:
                break
            for _ in range(k):
                l = list(a.enfants(n))
                if len(l) >= 2 and a.compte(l[0]) == a.compte(l[1]):
                    return True
                if not l:
                    break
                n = l[0]
        return False

    def test_bornes_de_proposition(self):
        a = spm.ArbreSuffixes(24)
        a.ajouter(0, list(range(30)))
        self.assertEqual(a.deviner([5], 6)[0], [])                 # contexte d'un jeton : aucune longueur m < 1
        self.assertEqual(a.deviner([4, 5], 6), ([6], 1.0, 1))      # m = 1 : au plus min(k, m) = 1 jeton
        self.assertEqual(a.deviner([3, 4, 5], 6), ([6, 7], 2.0, 2))
        self.assertEqual(a.deviner(list(range(10)), 3)[0], [10, 11, 12])   # k borne
        # la profondeur borne correspondance + proposition : m = 3 ne laisse qu'un jeton, m = 2 en donne deux
        b = spm.ArbreSuffixes(4)
        b.ajouter(0, list(range(10)))
        self.assertEqual(b.deviner([0, 1, 2, 3], 6), ([4, 5], 2.0, 2))
        # seuil de probabilité : chaque suivant à 1/11 est sous 0,1
        c = spm.ArbreSuffixes(24)
        for s in range(11):
            c.ajouter(s, [7, 10 + s])
        self.assertEqual(c.deviner([0, 7], 3)[0], [])
        # à 1/10, il passe (>= 0,1)
        d = spm.ArbreSuffixes(24)
        for s in range(10):
            d.ajouter(s, [7, 10 + s])
        self.assertEqual(len(d.deviner([0, 7], 3)[0]), 1)

    def test_base_figee_equivaut_a_un_arbre_entier(self):
        rng = random.Random(4)
        for essai in range(30):
            D = rng.choice([4, 8])
            pre = [rng.randrange(4) for _ in range(rng.randrange(1, 30))]
            suite = [rng.randrange(4) for _ in range(rng.randrange(0, 30))]
            base = spm.ArbreSuffixes(D)
            base.ajouter(0, pre)
            act = list(base.actifs.pop(0))
            o = spm.ArbreSuffixes(D, base)
            o.seqs[0] = array.array("i", pre)
            o.actifs[0] = act
            o.ajouter(0, suite)
            plein = spm.ArbreSuffixes(D)
            plein.ajouter(0, pre + suite)
            self.assertEqual(dict(chaines(o)), dict(chaines(plein)))
            for _ in range(10):
                ctx = [rng.randrange(4) for _ in range(D)]
                self.assertEqual(o.deviner(ctx, 3), plein.deviner(ctx, 3))
            # la base n'a pas bougé
            self.assertEqual(dict(chaines(base)), dict(chaines(_arbre(D, pre))))


def _arbre(D, q):
    a = spm.ArbreSuffixes(D)
    a.ajouter(0, q)
    return a


class TestCache(unittest.TestCase):
    def test_eviction_fifo(self):
        c = spm.CacheSuffixes(8, max_requetes=2)
        for r in ("a", "b", "c"):
            c.demarrer(r, spm.ArbreSuffixes(8))
            c.ajouter_reponse(r, [1, 2, 3])
            c.arreter(r)
        self.assertEqual(list(c.req_seq), ["b", "c"])
        self.assertEqual(c.glob.compte(0), 6)

    def test_reponses_en_cours_visibles_et_local_a_egalite(self):
        c = spm.CacheSuffixes(8)
        c.demarrer("a", _arbre(8, [5, 6]))
        c.ajouter_reponse("a", [1, 2, 3, 4])           # en cours, déjà dans l'arbre global
        c.demarrer("b", _arbre(8, [9, 9]))
        (toks, score, m), src = c.deviner("b", [9, 1, 2], 3)
        self.assertEqual((toks, src), ([3, 4], "global"))
        # le prompt de la requête est dans son arbre local ; à score égal, le local gagne
        c.demarrer("x", _arbre(8, [1, 2, 3, 4, 0]))
        (toks, score, m), src = c.deviner("x", [7, 1, 2], 3)
        self.assertEqual(src, "local")

    def test_cache_nul_coupe_l_arbre_global(self):
        c = spm.CacheSuffixes(8, max_requetes=0)
        c.demarrer("a", _arbre(8, [1]))
        c.ajouter_reponse("a", [1, 2, 3])
        self.assertEqual(c.glob.compte(0), 0)


class TestRouteur(unittest.TestCase):
    def test_meme_regle_que_le_routeur(self):
        try:
            from charge.routeur import instance_de
        except Exception as e:  # pragma: no cover
            self.skipTest(f"charge.routeur non importable : {e}")
        for i in range(200):
            conv = f"W1-ind-{i:02d}#{i * 7919}"
            for n in (2, 3):
                self.assertEqual(spm.instance_de(conv, n), instance_de({"x-conversation": conv}, {}, n))


class TestSimulation(unittest.TestCase):
    def _convs(self, n=12, graine=5):
        rng = random.Random(graine)
        pre = array.array("i", [rng.randrange(50) for _ in range(40)])
        gabarits = [[rng.randrange(50, 80) for _ in range(rng.randrange(5, 20))] for _ in range(3)]
        convs = []
        for c in range(n):
            prompt = array.array("i", pre) + array.array("i", [100 + c, 101 + c])
            appels = []
            for j in range(3):
                rep = array.array("i", gabarits[(c + j) % 3] + [99])
                appels.append((array.array("i", prompt), rep, j % 2 == 0))
                prompt = prompt + rep + array.array("i", [7, 7])
            convs.append((f"c{c}", appels))
        return convs

    def test_conservation_et_bornes(self):
        convs = self._convs()
        for moteurs in (1, 2, 3):
            for k in (3, 6):
                finies, meta = spm.simuler(convs, moteurs, k, places=4)
                self.assertEqual(len(finies), sum(len(a) for _, a in convs))
                for r in finies:
                    self.assertLessEqual(r["acceptes"], r["proposes"])
                    self.assertLessEqual(r["proposes"], k * r["pas"])
                    # chaque pas émet les acceptés + 1, sauf le dernier s'il accepte tout le reste
                    if r["jetons"] == 1:
                        self.assertEqual(r["pas"], 0)
                    else:
                        self.assertIn(r["jetons"] - 1, (r["acceptes"] + r["pas"], r["acceptes"] + r["pas"] - 1))
                self.assertEqual(meta["prefixe_commun"], 40)

    def test_un_moteur_apprend_plus_vite(self):
        convs = self._convs(30)
        un, _ = spm.simuler(convs, 1, 4, places=6)
        trois, _ = spm.simuler(convs, 3, 4, places=6)
        a1, a3 = spm.agreger(un), spm.agreger(trois)
        self.assertGreater(a1["acceptes_par_pas"], 1.0)        # réponses répétées : beaucoup de jetons acceptés
        self.assertGreaterEqual(a1["acceptes_par_pas"] + 1e-9, a3["acceptes_par_pas"] - 0.3)

    def test_repartition_par_conversation(self):
        convs = self._convs(20)
        finies, _ = spm.simuler(convs, 3, 3, places=5)
        for r in finies:
            self.assertEqual(r["moteur"], spm.instance_de(r["conv"], 3))


if __name__ == "__main__":
    unittest.main()
