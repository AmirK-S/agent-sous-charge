"""Tests de outils/reparation_26b_lora.py sur le Gemma 4 MoE minuscule de outils/test_distillation_lora.py (processeur du Mac).

Vérifie : l'adaptateur de départ est chargé exactement (avec un taux nul, l'adaptateur rendu est celui du départ, au bit
près) ; avec un taux non nul, il bouge et garde la trace de son origine ; refus d'une autre empreinte, d'un autre rang,
de `--controle`.

  ~/.cache/agent-sous-charge/venv-vllm-cpu/bin/python -m unittest outils.test_reparation_26b_lora
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

DEPOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, DEPOT)
from outils.test_distillation_lora import PRET, donnees, lancer, petit_modele  # noqa: E402

if PRET:
    import torch


def continuer(*args):
    r = subprocess.run([sys.executable, os.path.join(DEPOT, "outils", "reparation_26b_lora.py"), *args],
                       capture_output=True, text=True)
    return r.returncode, r.stdout[-2000:] + r.stderr[-3000:]


def sha(f):
    import hashlib
    return hashlib.sha256(open(f, "rb").read()).hexdigest()


@unittest.skipUnless(PRET, "torch, transformers ou le tokenizer de Gemma 4 absents")
class TestContinuation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.base, cls.ad = os.path.join(cls.d, "base"), os.path.join(cls.d, "depart")
        cls.data = os.path.join(cls.d, "donnees.jsonl")
        petit_modele(cls.base)
        donnees(cls.data)
        lancer("entrainer", "--donnees", cls.data, "--modele", cls.base, "--sortie", cls.ad, "--epoques", "2",
               "--accumulation", "2", "--lr", "3e-3", "--part-val", "0.2", "--rang", "4")
        cls.h = sha(os.path.join(cls.ad, "adaptateur.safetensors"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def tenseurs(self, dossier):
        from safetensors.torch import load_file
        return load_file(os.path.join(dossier, "adaptateur.safetensors"))

    def courir(self, nom, lr, h=None, rang="4", en_plus=()):
        s = os.path.join(self.d, nom)
        return s, continuer("--initial", self.ad, "--sha256-initial", h or self.h, "--", "--donnees", self.data,
                            "--modele", self.base, "--sortie", s, "--epoques", "1", "--accumulation", "2", "--lr", lr,
                            "--part-val", "0.2", "--rang", rang, *en_plus)

    def test_taux_nul_rend_le_depart_au_bit_pres(self):
        s, (code, log) = self.courir("nul", "0")
        self.assertEqual(code, 0, log)
        a, b = self.tenseurs(self.ad), self.tenseurs(s)
        self.assertEqual(sorted(a), sorted(b))
        for k in a:
            self.assertTrue(torch.equal(a[k], b[k]), k)
        meta = json.load(open(os.path.join(s, "adaptateur.json")))
        self.assertEqual(meta["adaptateur_initial"]["sha256"], self.h)
        # la perte de validation de départ est celle de l'adaptateur de départ, pas celle d'un LoRA neuf (B = 0)
        v_dep = [json.loads(x) for x in open(os.path.join(self.ad, "entrainement.jsonl"))]
        v_dep = [x["perte"] for x in v_dep if x["evenement"] == "validation"][-1]
        v0 = [json.loads(x) for x in open(os.path.join(s, "entrainement.jsonl"))]
        v0 = [x["perte"] for x in v0 if x["evenement"] == "validation"][0]
        self.assertAlmostEqual(v0, v_dep, places=3)

    def test_taux_non_nul_bouge_et_garde_l_origine(self):
        s, (code, log) = self.courir("pas", "3e-3")
        self.assertEqual(code, 0, log)
        a, b = self.tenseurs(self.ad), self.tenseurs(s)
        self.assertTrue(any(not torch.equal(a[k], b[k]) for k in a))
        self.assertEqual(json.load(open(os.path.join(s, "adaptateur.json")))["adaptateur_initial"]["sha256"], self.h)

    def test_refus(self):
        _, (code, log) = self.courir("mauvais-sha", "0", h="0" * 64)
        self.assertNotEqual(code, 0); self.assertIn("empreinte", log)
        _, (code, log) = self.courir("mauvais-rang", "0", rang="8")
        self.assertNotEqual(code, 0); self.assertIn("rang", log)
        _, (code, log) = self.courir("controle", "0", en_plus=("--controle", "x.json"))
        self.assertNotEqual(code, 0); self.assertIn("--controle refusé", log)
        # « --alpha=8 » : lu comme argparse le lira, refusé (l'adaptateur de départ a alpha 32)
        _, (code, log) = self.courir("alpha-egal", "0", en_plus=("--alpha=8",))
        self.assertNotEqual(code, 0); self.assertIn("alpha", log)

    def test_adaptateur_partiel_code_3(self):
        s, (code, log) = self.courir("borne", "3e-3", en_plus=("--duree-max-min", "0"))
        self.assertEqual(code, 3, log)
        self.assertIn("adaptateur_partiel", log)


if __name__ == "__main__":
    unittest.main()
