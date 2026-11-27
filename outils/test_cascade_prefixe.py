"""Tests à sec de l'attention en cascade (E3 v25, kernel/cascade_prefixe), sur le Mac, sans torch ni carte.

Lancer : python3 -m unittest outils/test_cascade_prefixe.py -v

Ce qu'ils montrent :
  - le plan trouve les blocs communs, et refuse quand il le faut (blocs différents, préfixe trop court, requête qui
    commence dans le préfixe, requête seule) ;
  - la cascade (préfixe une fois, partie propre, fusion par la LSE) rend exactement l'attention causale habituelle,
    avec plusieurs têtes de requête par tête KV, des requêtes de 4 tokens (MTP), un préremplissage mêlé au décodage,
    et des pages partagées ;
  - le greffon ne fait rien sans AGENT_CASCADE_PREFIXE ; avec, il enveloppe `FlashAttentionImpl.forward` et retombe
    sur le chemin d'origine quand la cascade ne s'applique pas.
Ce qu'ils ne montrent pas : la justesse et la vitesse sur la carte, avec FA4 et `merge_attn_states` en BF16. C'est
`kernel/cascade_prefixe/banc_cascade.py`, en R1.
"""
import os
import pathlib
import random
import subprocess
import sys
import tempfile
import textwrap
import unittest

ICI = pathlib.Path(__file__).resolve().parent.parent
K = ICI / "kernel" / "cascade_prefixe"
sys.path.insert(0, str(K))
import plan as pl  # noqa: E402
import reference as ref  # noqa: E402


class A_Plan(unittest.TestCase):
    def test_blocs_communs(self):
        t = [[0, 1, 2, 3, 10], [0, 1, 2, 3, 11], [0, 1, 2, 4, 12]]
        self.assertEqual(pl.blocs_communs(t, [20, 20, 20], [1, 1, 1], 4), 3)

    def test_borne_par_le_premier_token_de_requete(self):
        t = [[0, 1, 2, 3, 10], [0, 1, 2, 3, 11]]
        # la 2e requête préremplit à partir de la position 6 : le préfixe doit finir avant, donc 1 bloc de 4 tokens
        self.assertEqual(pl.blocs_communs(t, [20, 20], [1, 14], 4), 1)

    def test_refus(self):
        self.assertIsNone(pl.planifier([[0, 1]], [8], [1], 4, prefixe_min=4))                        # seule
        self.assertIsNone(pl.planifier([[0, 1], [5, 1]], [8, 8], [1, 1], 4, prefixe_min=4))          # rien de commun
        self.assertIsNone(pl.planifier([[0, 1], [0, 2]], [8, 8], [1, 1], 4, prefixe_min=8))          # trop court
        p = pl.planifier([[0, 1, 2], [0, 1, 3]], [12, 11], [4, 1], 4, prefixe_min=4)
        self.assertEqual((p.blocs, p.tokens, p.seqused_suffixe), (2, 8, (4, 3)))

    def test_gemma(self):
        """Le préfixe des outils figés (5 568 tokens) en pages de 32 : 174 blocs communs."""
        t = [list(range(174)) + [1000 + 10 * r + k for k in range(23)] for r in range(19)]
        p = pl.planifier(t, [6_290] * 19, [4] * 19, 32)
        self.assertEqual(p.blocs, 174)


def _cas(graine, R=4, H=4, HKV=2, D=8, BS=4, PB=3):
    """Un cache par pages, le préfixe (PB blocs) partagé, des parties propres de longueurs différentes."""
    rnd = random.Random(graine)
    vec = lambda: [rnd.gauss(0, 1) for _ in range(D)]  # noqa: E731
    cache, tables, longueurs, q = {}, [], [], []
    for b in range(PB):
        cache[b] = [[(vec(), vec()) for _ in range(HKV)] for _ in range(BS)]
    suivant = PB
    qlens = [4, 4, 1, 6][:R] + [4] * max(0, R - 4)          # MTP, MTP, décodage simple, préremplissage
    for r in range(R):
        L = PB * BS + rnd.randint(1, 9) + qlens[r]
        nb = -(-L // BS)
        t = list(range(PB))
        for _ in range(nb - PB):
            cache[suivant] = [[(vec(), vec()) for _ in range(HKV)] for _ in range(BS)]
            t.append(suivant); suivant += 1
        tables.append(t); longueurs.append(L)
        q.append([[vec() for _ in range(H)] for _ in range(qlens[r])])
    return q, cache, tables, longueurs, BS, D ** -0.5, H // HKV, qlens


class B_Justesse(unittest.TestCase):
    def test_la_cascade_rend_l_attention_habituelle(self):
        for g in range(6):
            q, cache, tables, longueurs, bs, ech, tpk, qlens = _cas(g)
            plan = pl.planifier(tables, longueurs, qlens, bs, prefixe_min=bs)
            self.assertIsNotNone(plan)
            a = ref.attention_complete(q, cache, tables, longueurs, bs, ech, tpk)
            b = ref.attention_cascade(q, cache, tables, longueurs, bs, ech, tpk, plan)
            ecart = max(abs(x - y) for ra, rb in zip(a, b) for ja, jb in zip(ra, rb)
                        for ha, hb in zip(ja, jb) for x, y in zip(ha, hb))
            self.assertLess(ecart, 1e-12, f"graine {g}")

    def test_un_plan_faux_se_voit(self):
        """Contrôle du test : un préfixe pris d'un bloc trop loin donne un autre résultat."""
        q, cache, tables, longueurs, bs, ech, tpk, qlens = _cas(1)
        bon = pl.planifier(tables, longueurs, qlens, bs, prefixe_min=bs)
        faux = pl.Plan(bon.blocs + 1, bon.tokens + bs, bon.seqused_suffixe)
        a = ref.attention_complete(q, cache, tables, longueurs, bs, ech, tpk)
        b = ref.attention_cascade(q, cache, tables, longueurs, bs, ech, tpk, faux)
        self.assertGreater(max(abs(x - y) for x, y in zip(a[1][0][0], b[1][0][0])), 1e-6)

    def test_fusion(self):
        o, l = ref.fusionner([1.0, 0.0], 0.0, [0.0, 1.0], 0.0)
        self.assertEqual(o, [0.5, 0.5]); self.assertAlmostEqual(l, 0.6931471805599453)


class C_Greffon(unittest.TestCase):
    def lancer(self, env_en_plus):
        with tempfile.TemporaryDirectory() as d:
            r = pathlib.Path(d)
            back = r / "vllm/v1/attention/backends"; back.mkdir(parents=True)
            for p in ("vllm", "vllm/v1", "vllm/v1/attention", "vllm/v1/attention/backends"):
                (r / p / "__init__.py").write_text("")
            (back / "flash_attn.py").write_text(textwrap.dedent("""
                class AttentionType:
                    DECODER = "decoder"
                def is_quantized_kv_cache(x): return False
                def canonicalize_singleton_dim_strides(x): return x
                def flash_attn_varlen_func(**k): raise AssertionError("ne doit pas servir ici")
                class FlashAttentionImpl:
                    def forward(self, layer, query, key, value, kv_cache, attn_metadata, output,
                                output_scale=None, output_block_scale=None):
                        return "origine"
            """))
            (r / "torch").mkdir(); (r / "torch" / "__init__.py").write_text(textwrap.dedent("""
                class Tensor: pass
                class _Cuda:
                    @staticmethod
                    def is_current_stream_capturing(): return False
                cuda = _Cuda()
            """))
            code = ("from vllm.v1.attention.backends.flash_attn import FlashAttentionImpl as I; "
                    "print(hasattr(I, '_greffon_cascade_e3'), I().forward(None, None, None, None, None, None, None))")
            env = dict(os.environ, PYTHONPATH=f"{K / 'greffon'}{os.pathsep}{r}")
            env.pop("AGENT_CASCADE_PREFIXE", None); env.update(env_en_plus)
            p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=d)
            return p.stdout.split(), p.stderr

    def test_inactif_par_defaut(self):
        self.assertEqual(self.lancer({})[0], ["False", "origine"])

    def test_actif_et_retombe_sur_l_origine_sans_metadonnees(self):
        sortie, err = self.lancer({"AGENT_CASCADE_PREFIXE": "1"})
        self.assertEqual(sortie, ["True", "origine"], err)


if __name__ == "__main__":
    unittest.main()
