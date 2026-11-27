"""Tests à sec de la voie du kernel « FP8 réparé » (E3 v18, banc/kernel-plan.md section 2.16), sur le Mac, sans GPU.

Lancer : python3 -m unittest outils/test_kernel_fp8.py -v

Ce qu'ils montrent :
  - le correctif s'applique aux sources épinglées (flash-attention de vLLM, commit 9cd61de), compile, laisse le
    chemin d'origine en place, et refuse une version différente ;
  - le greffon ne fait rien sans AGENT_FA4_FP8_PAGE ; avec, il charge la copie corrigée et rend des pages de 32 ;
  - les pages lues par une tuile sont celles des tokens de la tuile ;
  - les quatre points d'arrêt tranchent comme écrit.
Ce qu'ils ne montrent pas : que le noyau tourne. CuTe DSL ne compile que pour une carte SM90 : c'est l'étape K2.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest

ICI = pathlib.Path(__file__).resolve().parent.parent
K = ICI / "kernel" / "fa4_fp8_pages"
sys.path.insert(0, str(K))
import decisions  # noqa: E402
import patcher  # noqa: E402
import banc_attention  # noqa: E402

SOURCE = pathlib.Path.home() / ".cache/agent-sous-charge/sources/flash-attention-vllm/flash_attn/cute"


@unittest.skipUnless((SOURCE / "flash_fwd_sm90.py").exists(), "sources de flash-attention (vLLM, 9cd61de) absentes")
class A_Correctif(unittest.TestCase):
    def test_s_applique_et_compile(self):
        with tempfile.TemporaryDirectory() as d:
            faits = patcher.corriger(SOURCE, pathlib.Path(d) / "cute")
            self.assertEqual([p.name for p in faits], ["interface.py", "flash_fwd_sm90.py"])
            noyau = faits[1].read_text()
            # le chemin d'origine reste : une seule copie TMA par tuile quand la page vaut la tuile
            self.assertIn("stage_copies_K = [stage_copy_K]", noyau)
            self.assertIn("return 1", noyau)
            self.assertIn("stride=(1, self.tile_n)", noyau)
            inter = faits[0].read_text()
            self.assertIn("page_size if fp8_kv_dequant else None", inter)       # clé de compilation
            self.assertIn("and not fp8_kv_dequant", inter)                      # TMA gardé pour le FP8

    def test_refuse_une_autre_version_et_une_seconde_passe(self):
        texte = (SOURCE / "interface.py").read_text()
        with self.assertRaises(SystemExit):
            patcher.appliquer(texte.replace("got page_size={page_size}. ", "autre"), patcher.INTERFACE, "interface.py")
        une = patcher.appliquer(texte, patcher.INTERFACE, "interface.py")
        with self.assertRaises(SystemExit):
            patcher.appliquer(une, patcher.INTERFACE, "interface.py")


class B_Greffon(unittest.TestCase):
    """Un faux vLLM : la classe du moteur d'attention et le paquet cute, d'origine et corrigé."""

    def lancer(self, env_en_plus):
        with tempfile.TemporaryDirectory() as d:
            racine = pathlib.Path(d)
            back = racine / "vllm/v1/attention/backends"
            back.mkdir(parents=True)
            for p in ("vllm", "vllm/v1", "vllm/v1/attention", "vllm/v1/attention/backends", "vllm/vllm_flash_attn"):
                (racine / p).mkdir(parents=True, exist_ok=True)
                (racine / p / "__init__.py").write_text("")
            (back / "flash_attn.py").write_text(textwrap.dedent("""
                class FlashAttentionBackend:
                    @staticmethod
                    def _get_sm90_fa4_fp8_kv_block_size(kv_cache_spec=None):
                        return 64
                    @classmethod
                    def get_preferred_block_size(cls, default_block_size):
                        if b := cls._get_sm90_fa4_fp8_kv_block_size():
                            return max(default_block_size, b)
                        return default_block_size
            """))
            for nom, marque in (("vllm/vllm_flash_attn/cute", "origine"), ("copie/cute", "corrigee")):
                (racine / nom).mkdir(parents=True, exist_ok=True)
                (racine / nom / "__init__.py").write_text(f"QUI = '{marque}'\n")
                (racine / nom / "interface.py").write_text(f"QUI = '{marque}'\n")
            code = ("import vllm.vllm_flash_attn.cute.interface as i; "
                    "from vllm.v1.attention.backends.flash_attn import FlashAttentionBackend as B; "
                    "print(i.QUI, B._get_sm90_fa4_fp8_kv_block_size(), B.get_preferred_block_size(16))")
            env = dict(os.environ, PYTHONPATH=f"{K / 'greffon'}{os.pathsep}{racine}")
            env.pop("AGENT_FA4_FP8_PAGE", None)
            env.update({k: v.replace("@COPIE@", str(racine / "copie/cute")) for k, v in env_en_plus.items()})
            r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=d)
            return r.stdout.split(), r.stderr

    def test_inactif_par_defaut(self):
        sortie, _ = self.lancer({})
        self.assertEqual(sortie, ["origine", "64", "64"])

    def test_actif(self):
        sortie, err = self.lancer({"AGENT_FA4_FP8_PAGE": "32", "AGENT_FA4_CUTE_DIR": "@COPIE@"})
        self.assertEqual(sortie, ["corrigee", "32", "16"], err)

    def test_page_invalide(self):
        sortie, err = self.lancer({"AGENT_FA4_FP8_PAGE": "24", "AGENT_FA4_CUTE_DIR": "@COPIE@"})
        self.assertEqual(sortie, [])
        self.assertIn("diviseur de 64", err)


class C_Pages(unittest.TestCase):
    def test_une_tuile_lit_les_pages_de_ses_tokens(self):
        """La tranche j de la tuile n lit la colonne n*ppt + j de la table : celle du token n*64 + j*ps."""
        for ps in (16, 32, 64):
            ppt = 64 // ps
            for t in range(0, 4096):
                n, r = divmod(t, 64)
                j = r // ps
                self.assertEqual(n * ppt + j, t // ps)

    def test_banc_a_sec(self):
        self.assertEqual(banc_attention.main(["a-sec"]), 0)
        self.assertTrue(banc_attention.pages_coherentes(6300, 4, 32, 1024))
        self.assertFalse(banc_attention.pages_coherentes(6300, 4, 32, 1023))


class D_Decisions(unittest.TestCase):
    def test_k1(self):
        t = {("fa4_bf16", "decodage"): 1.0, ("fa4_bf16", "preremplissage"): 2.0,
             ("triton_fp8", "decodage"): 1.08, ("triton_fp8", "preremplissage"): 2.1}
        self.assertEqual(decisions.k1(t)["voie"], "triton")
        t[("triton_fp8", "preremplissage")] = 2.4
        self.assertEqual(decisions.k1(t)["voie"], "noyau")

    def test_k2(self):
        self.assertTrue(decisions.k2(0, 0.0, True, 1.02, 1.0)["suite"])
        self.assertTrue(decisions.k2(1, 5e-5, True, 1.0, 1.0)["suite"])
        self.assertFalse(decisions.k2(1, 1e-3, True, 1.0, 1.0)["suite"])
        self.assertFalse(decisions.k2(0, 0.0, False, 1.0, 1.0)["suite"])
        self.assertFalse(decisions.k2(0, 0.0, True, 1.06, 1.0)["suite"])

    def test_k3(self):
        self.assertTrue(decisions.k3("x\nkv lcm block sizes 32\n", "équivalent")["suite"])
        self.assertEqual(decisions.k3("kv lcm block sizes 64", "équivalent")["lcm"], 64)
        self.assertFalse(decisions.k3("kv lcm block sizes 32", "indécis")["suite"])

    def test_k4_le_seuil_ecrit_d_avance(self):
        self.assertTrue(decisions.k4(13_000, 13_700, 1.0)["retenu"])        # +5,4 %
        self.assertFalse(decisions.k4(13_000, 13_600, 1.0)["retenu"])       # +4,6 % : sous le seuil
        self.assertFalse(decisions.k4(13_000, 14_500, 3.5)["retenu"])       # qualité

    def test_ulp(self):
        self.assertEqual(decisions.ulp_fp16([1.0, 2.0], [1.0, 2.0]), (0, 0.0))
        m, part = decisions.ulp_fp16([1.0, 2.0], [1.0009765625, 2.0])
        self.assertEqual((m, part), (1, 0.5))


if __name__ == "__main__":
    unittest.main()
