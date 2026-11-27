"""Tests de pod/distiller_26b.py sur un Gemma 4 MoE minuscule (même architecture que le 26B-A4B : routeur, experts 3D,
MLP dense partagée, couche globale où K sert de V, plafonnement des logits), sur le processeur du Mac.

Vérifie : les cibles LoRA (et elles seules), la perte qui baisse, la tête appliquée aux seules positions cibles égale
aux logits du modèle, puis la fusion : mêmes clés, types et formes que l'original, seuls les poids visés changent, et
le modèle fusionné rechargé donne les mêmes logits que le modèle d'origine avec l'adaptateur posé.

  ~/.cache/agent-sous-charge/venv-vllm-cpu/bin/python -m unittest outils.test_distillation_lora
(sauté si torch, transformers ou le tokenizer de Gemma 4 manquent ; jamais de poids téléchargés)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

DEPOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOK = os.path.expanduser("~/.cache/agent-sous-charge/tokenizers/gemma-4-26b-a4b")
try:
    import torch
    import transformers  # noqa: F401
    PRET = os.path.exists(os.path.join(TOK, "tokenizer.json"))
except ImportError:
    PRET = False


def petit_modele(dossier):
    from transformers import Gemma4Config, Gemma4ForConditionalGeneration
    c = json.load(open(os.path.join(TOK, "config.json")))
    c["text_config"].update(hidden_size=64, intermediate_size=48, moe_intermediate_size=16, num_experts=4, top_k_experts=2,
                            num_hidden_layers=3, num_attention_heads=2, num_key_value_heads=1, num_global_key_value_heads=1,
                            head_dim=16, global_head_dim=32, layer_types=["sliding_attention", "sliding_attention", "full_attention"])
    c["vision_config"].update(hidden_size=32, intermediate_size=32, num_hidden_layers=1, num_attention_heads=2,
                              num_key_value_heads=2, head_dim=16)
    c["audio_config"] = None
    torch.manual_seed(0)
    m = Gemma4ForConditionalGeneration(Gemma4Config(**{k: v for k, v in c.items() if k != "architectures"}))
    m.to(torch.bfloat16).save_pretrained(dossier, max_shard_size="20MB")   # plusieurs fichiers, comme le vrai
    for f in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "generation_config.json"):
        if os.path.exists(os.path.join(TOK, f)):
            shutil.copy(os.path.join(TOK, f), dossier)


def donnees(chemin, n=6):
    sys.path.insert(0, DEPOT)
    from outils import distillation_donnees as dd
    from outils.test_distillation import OUTILS, FauxBanc, messages_reussis
    r = dd.Rendu()
    with open(chemin, "w") as f:
        for k in range(n):
            msgs = [{"role": "system", "content": FauxBanc().systeme("S1-a", k)}] + messages_reussis(str(10_000 + k))
            f.write(json.dumps({"id": f"S1-a#{k}", "morceaux": dd.morceaux(msgs, OUTILS, r), "messages": msgs}) + "\n")


def lancer(*args):
    r = subprocess.run([sys.executable, os.path.join(DEPOT, "pod", "distiller_26b.py"), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(r.stdout[-2000:] + r.stderr[-3000:])
    return r.stdout


@unittest.skipUnless(PRET, "torch, transformers ou le tokenizer de Gemma 4 absents")
class TestLoRA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.base, cls.ad, cls.fus = (os.path.join(cls.d, x) for x in ("base", "adaptateur", "fusionne"))
        petit_modele(cls.base)
        donnees(os.path.join(cls.d, "donnees.jsonl"))
        lancer("entrainer", "--donnees", os.path.join(cls.d, "donnees.jsonl"), "--modele", cls.base, "--sortie", cls.ad,
               "--epoques", "4", "--accumulation", "2", "--lr", "3e-3", "--part-val", "0.2", "--journal-tous", "1", "--rang", "4")
        lancer("fusionner", "--modele", cls.base, "--adaptateur", cls.ad, "--sortie", cls.fus)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def lignes(self):
        return [json.loads(x) for x in open(os.path.join(self.ad, "entrainement.jsonl"))]

    def test_cibles_exactes(self):
        meta = json.load(open(os.path.join(self.ad, "adaptateur.json")))
        c = meta["cibles"]
        self.assertEqual(len(c), 3 * 3 + 4 + 4 + 3)          # MLP dense ×3 ; q k v o ×2 ; q k o (global, K = V)
        self.assertNotIn("model.language_model.layers.2.self_attn.v_proj", c)
        self.assertFalse([x for x in c if any(m in x for m in ("router", "experts", "vision", "embed", "lm_head"))])

    def test_la_perte_baisse(self):
        v = [x["perte"] for x in self.lignes() if x["evenement"] == "validation"]
        p = [x["perte"] for x in self.lignes() if x["evenement"] == "pas"]
        self.assertLess(v[-1], v[0])
        self.assertLess(p[-1], p[0])
        d = next(x for x in self.lignes() if x["evenement"] == "donnees")
        self.assertGreater(d["tokens_cibles"], 0)
        self.assertLess(d["tokens_cibles"], d["tokens"] / 4)   # la perte ne porte que sur les sorties du modèle

    def test_fusion_meme_format_seuls_poids_vises(self):
        from safetensors import safe_open
        f = json.load(open(os.path.join(self.fus, "fusion.json")))
        self.assertEqual(f["poids_modifies"], f["modules"])
        noms = sorted(x for x in os.listdir(self.base) if x.endswith(".safetensors"))
        self.assertEqual(noms, sorted(x for x in os.listdir(self.fus) if x.endswith(".safetensors")))
        self.assertGreater(len(noms), 1)
        changes = set()
        for n in noms:
            with safe_open(os.path.join(self.base, n), "pt") as a, safe_open(os.path.join(self.fus, n), "pt") as b:
                self.assertEqual(sorted(a.keys()), sorted(b.keys()))
                for k in a.keys():
                    x, y = a.get_tensor(k), b.get_tensor(k)
                    self.assertEqual((x.dtype, x.shape), (y.dtype, y.shape))
                    if not torch.equal(x, y):
                        changes.add(k)
        meta = json.load(open(os.path.join(self.ad, "adaptateur.json")))
        self.assertEqual(changes, {f"{c}.weight" for c in meta["cibles"]})

    def test_fusionne_egal_base_plus_adaptateur(self):
        sys.path.insert(0, os.path.join(DEPOT, "pod"))
        import distiller_26b as d26
        from safetensors.torch import load_file
        from transformers import Gemma4ForConditionalGeneration
        meta = json.load(open(os.path.join(self.ad, "adaptateur.json")))
        m0 = Gemma4ForConditionalGeneration.from_pretrained(self.base, dtype=torch.float32).eval()
        poses, _ = d26.poser_lora(m0, meta["rang"], meta["alpha"], meta["cibles"])
        ad = load_file(os.path.join(self.ad, "adaptateur.safetensors"))
        for n, e in poses.items():
            e.lora_A.data.copy_(ad[f"{n}.lora_A"]); e.lora_B.data.copy_(ad[f"{n}.lora_B"])
        m1 = Gemma4ForConditionalGeneration.from_pretrained(self.fus, dtype=torch.float32).eval()
        # poids : exactement W + (alpha / rang) · B · A, calculé en FP32 et rangé en BF16
        base = {}
        from safetensors import safe_open
        for n in os.listdir(self.base):
            if n.endswith(".safetensors"):
                with safe_open(os.path.join(self.base, n), "pt") as f0, safe_open(os.path.join(self.fus, n), "pt") as f1:
                    for c in meta["cibles"]:
                        if f"{c}.weight" in f0.keys():
                            w = f0.get_tensor(f"{c}.weight")
                            attendu = (w.float() + (ad[f"{c}.lora_B"] @ ad[f"{c}.lora_A"]) * meta["alpha"] / meta["rang"]).to(w.dtype)
                            self.assertTrue(torch.equal(attendu, f1.get_tensor(f"{c}.weight")), c)
                            base[c] = True
        self.assertEqual(len(base), len(meta["cibles"]))
        # logits : le fusionné rechargé suit la base + adaptateur, à l'arrondi BF16 près, bien plus près que la base seule
        x = torch.randint(0, 260_000, (1, 40))
        with torch.no_grad():
            a, b = m0(input_ids=x).logits, m1(input_ids=x).logits
            c = Gemma4ForConditionalGeneration.from_pretrained(self.base, dtype=torch.float32).eval()(input_ids=x).logits
        arrondi, effet = (a - b).abs().mean().item(), (a - c).abs().mean().item()
        self.assertGreater(effet, 0.0)
        self.assertLess(arrondi, 0.2 * effet, (arrondi, effet))


if __name__ == "__main__":
    unittest.main()
