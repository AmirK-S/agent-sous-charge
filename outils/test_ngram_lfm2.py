"""Tests de la simulation n-gram (outils/ngram_lfm2.py).

Le test principal compare notre index à un portage ligne à ligne de la règle de vLLM 0.32
(`vllm/v1/spec_decode/ngram_proposer.py`, `_find_longest_matched_ngram_and_propose_tokens`, KMP sur les jetons
retournés), sur des séquences aléatoires à petit vocabulaire (beaucoup de répétitions).

  python3 -m unittest outils/test_ngram_lfm2.py -v
"""
import array
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ngram_lfm2 as ng  # noqa: E402


def vllm_kmp(origin, min_ngram, max_ngram, max_model_len, k):
    """Portage en Python pur de la fonction numba de vLLM 0.32 (même logique, mêmes cas limites)."""
    total = len(origin)
    if total < min_ngram:
        return []
    k = min(k, max_model_len - total)
    if k <= 0:
        return []
    tokens = origin[::-1]
    lps = [0] * max_ngram
    longest, position, prev, i = 0, 0, 0, 1
    while i < total:
        if tokens[prev] == tokens[i]:
            prev += 1
            if prev >= longest:
                longest, position = prev, i
            if i < max_ngram:
                lps[i] = prev
            if prev == max_ngram:
                prev = lps[max_ngram - 1]
            i += 1
        elif prev != 0:
            prev = lps[prev - 1]
        else:
            i += 1
    if longest < min_ngram:
        return []
    start = total - 1 - position + longest
    k = min(k, total - start)
    return list(origin[start:start + k])


class TestRegleVllm(unittest.TestCase):
    def test_meme_proposition_que_vllm(self):
        r = random.Random(7)
        cas = 0
        for essai in range(300):
            vocab = r.choice((2, 3, 4, 6))
            seq = [r.randrange(vocab) for _ in range(r.randrange(1, 60))]
            n_min = r.randint(1, 4)
            n_max = r.randint(n_min, 6)
            k = r.randint(1, 8)
            idx = ng.IndexNgram(n_min, n_max)
            for j in range(1, len(seq)):
                idx.ajouter(seq, j)
            attendu = vllm_kmp(seq, n_min, n_max, 10 ** 6, k)
            self.assertEqual(list(idx.proposer(seq, len(seq), k)), attendu,
                             (seq, n_min, n_max, k))
            cas += bool(attendu)
        self.assertGreater(cas, 100)        # le test exerce vraiment des correspondances

    def test_incremental_egal_reconstruit(self):
        """Ajouter les jetons un à un donne la même proposition que vLLM sur chaque préfixe."""
        r = random.Random(3)
        seq = [r.randrange(3) for _ in range(80)]
        idx = ng.IndexNgram(2, 4)
        for t in range(1, len(seq) + 1):
            if t >= 2:
                idx.ajouter(seq, t - 1)
            self.assertEqual(list(idx.proposer(seq, t, 5)), vllm_kmp(seq[:t], 2, 4, 10 ** 6, 5))


class TestSimulation(unittest.TestCase):
    def _seq(self, ids, cibles, scenario="S1"):
        return (scenario, array.array("i", ids), cibles)

    def test_cible_recopiee_du_prompt(self):
        """Une cible qui recopie le prompt est presque entièrement acceptée ; une cible aléatoire, non."""
        r = random.Random(1)
        prompt = [r.randrange(1000) + 20 for _ in range(200)]
        ids = prompt + prompt[50:90]
        old = ng.PREFIXE
        ng.PREFIXE = 10
        try:
            res = ng.simuler([self._seq(ids, [[200, 240]])], 5, 3, 3, "vllm")["total"]
            self.assertEqual(res["jetons"], 40)
            self.assertGreaterEqual(res["jetons_par_pas"], 4.0)   # 3 pas à 1 (amorce), puis 6 par pas (5 + 1)
            ids2 = prompt + [r.randrange(1000) + 2000 for _ in range(40)]
            res2 = ng.simuler([self._seq(ids2, [[200, 240]])], 5, 3, 3, "vllm")["total"]
            self.assertEqual(res2["pas"], 40)                  # rien n'est accepté : un jeton par pas
        finally:
            ng.PREFIXE = old

    def test_global_aide_seulement_entre_conversations(self):
        r = random.Random(2)
        old = ng.PREFIXE
        ng.PREFIXE = 5
        try:
            phrase = [r.randrange(1000) + 3000 for _ in range(30)]
            a = [1, 2, 3, 4, 5] + [r.randrange(1000) + 20 for _ in range(50)]
            b = [1, 2, 3, 4, 5] + [r.randrange(1000) + 20 for _ in range(50)]
            s1 = self._seq(a + phrase, [[55, 85]])
            s2 = self._seq(b + phrase, [[55, 85]])
            loc = ng.simuler([s1, s2], 5, 3, 3, "vllm")["total"]
            glo = ng.simuler([s1, s2], 5, 3, 3, "vllm+global")["total"]
            self.assertGreater(glo["jetons_par_pas"], loc["jetons_par_pas"])
        finally:
            ng.PREFIXE = old


if __name__ == "__main__":
    unittest.main()
