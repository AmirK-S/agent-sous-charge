"""Tests à sec des correctifs du déchargement vers l'hôte (E3 v31, kernel/offload_hote).

Lancer : python3 -m unittest outils/test_offload_hote.py -v
Ils montrent : les correctifs s'appliquent aux sources épinglées de vLLM 0.32.0, compilent, gardent le chemin d'origine
sans les variables, et refusent une seconde passe ; le plan de chargement du micro-banc a la bonne taille.
Ils ne montrent pas : le débit sur la carte (c'est `banc_copie.py` en séance).
"""
import pathlib
import tempfile
import unittest

from kernel.offload_hote import banc_copie, patcher

SOURCE = pathlib.Path.home() / ".cache/agent-sous-charge/src/vllm/vllm"


@unittest.skipUnless((SOURCE / "v1/kv_offload/cpu/spec.py").exists(), "sources de vLLM 0.32.0 absentes")
class A_Correctifs(unittest.TestCase):
    def test_s_appliquent_et_compilent(self):
        with tempfile.TemporaryDirectory() as d:
            faits = patcher.corriger(SOURCE, pathlib.Path(d))
            self.assertEqual(len(faits), 3)
            spec = (pathlib.Path(d) / "v1/kv_offload/cpu/spec.py").read_text()
            self.assertIn('AGENT_OFFLOAD_PRIVE") == "1"', spec)
            self.assertIn("world_size == 1", spec)
            self.assertIn("current_platform.is_cuda_alike()", spec)          # le chemin d'origine reste
            gw = (pathlib.Path(d) / "v1/kv_offload/cpu/gpu_worker.py").read_text()
            self.assertIn("host_register(cpu_tensor.data_ptr(), cpu_tensor.nbytes)", gw)
            self.assertIn("pin_memory=pin_memory,", gw)                        # le chemin d'origine reste
            w = (pathlib.Path(d) / "v1/simple_kv_offload/worker.py").read_text()
            self.assertIn('AGENT_OFFLOAD_PRIO") == "normale"', w)

    def test_seconde_passe_refusee(self):
        texte = (SOURCE / "v1/simple_kv_offload/worker.py").read_text()
        avant, apres = patcher.CORRECTIFS["v1/simple_kv_offload/worker.py"][0]
        une = patcher.appliquer_texte(texte, avant, apres, "worker.py")
        with self.assertRaises(SystemExit):
            patcher.appliquer_texte(une, avant, apres, "worker.py")
        with self.assertRaises(SystemExit):
            patcher.appliquer_texte(texte.replace(avant, "autre"), avant, apres, "worker.py")


class B_Plan(unittest.TestCase):
    def test_un_chargement_fait_0_9_go(self):
        r = banc_copie.resume_plan(banc_copie.plan_chargement())
        self.assertEqual(r["descripteurs"], 50 * 32 + 10 * 23)
        self.assertAlmostEqual(r["go"], 0.899, delta=0.01)


if __name__ == "__main__":
    unittest.main()
