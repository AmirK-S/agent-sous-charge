"""Tests de pod/sft_lfm2.py sur un LFM2 MoE MINUSCULE (aléatoire, CPU, transformers et torch du venv de vLLM du Mac) :
cibles recalculées depuis la configuration (attention, convolutions, couches denses ; jamais experts ni routeur), perte
sur les seules cibles égale à celle de transformers avec les étiquettes du corpus, entraînement qui fait baisser la perte,
corpus d'une autre empreinte refusé, fusion exacte (le modèle fusionné rend les logits du modèle avec LoRA).

  PYTHONPATH=. ~/.cache/agent-sous-charge/venv-vllm-cpu/bin/python -W ignore -m unittest outils.test_sft_lfm2_torch
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
SFT = os.path.join(os.path.dirname(ICI), "pod", "sft_lfm2.py")
try:
    import torch
    import transformers
    PRET = hasattr(transformers, "Lfm2MoeConfig")
except ImportError:
    PRET = False


def charger_sft():
    spec = importlib.util.spec_from_file_location("sft_lfm2", SFT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def petit_modele(dossier):
    cfg = transformers.Lfm2MoeConfig(vocab_size=512, hidden_size=32, intermediate_size=64, moe_intermediate_size=16,
                                     num_hidden_layers=4, num_attention_heads=2, num_key_value_heads=1, num_experts=4,
                                     num_experts_per_tok=2, num_dense_layers=2,
                                     layer_types=["conv", "full_attention", "conv", "full_attention"], max_position_embeddings=4096,
                                     architectures=["Lfm2MoeForCausalLM"])
    torch.manual_seed(0)
    m = transformers.Lfm2MoeForCausalLM(cfg).float()
    m.save_pretrained(dossier, safe_serialization=True)
    return cfg


def petit_corpus(chemin, n=24, graine=1):
    import random
    r = random.Random(graine)
    with open(chemin, "w") as f:
        for i in range(n):
            ids = [1] + [r.randrange(10, 60) for _ in range(40)]
            ids[20:26] = [7, 8, 9, 10, 11, 7]   # un motif appris
            f.write(json.dumps({"id": f"T-{i % 6}#{i}", "k": 0, "tache": f"T-{i % 6}", "input_ids": ids,
                                "cibles": [[20, 26], [30, 33]]}) + "\n")
    return hashlib.sha256(open(chemin, "rb").read()).hexdigest()


@unittest.skipUnless(PRET, "torch et transformers avec Lfm2Moe (venv de vLLM du Mac)")
class TestSftLfm2(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.modele = os.path.join(self.t, "modele")
        self.cfg = petit_modele(self.modele)
        self.corpus = os.path.join(self.t, "corpus.jsonl")
        self.sha = petit_corpus(self.corpus)
        self.s = charger_sft()

    def lancer(self, *args):
        return subprocess.run([sys.executable, SFT, *args], capture_output=True, text=True,
                              env=dict(os.environ, PYTHONPATH=os.path.dirname(ICI)), timeout=600)

    def test_cibles_depuis_la_configuration(self):
        v = self.s.cibles_attendues(self.cfg)
        self.assertEqual(len(v), 2 * 2 + 2 * 4 + 2 * 3)   # 2 convolutions, 2 attentions, 2 couches denses
        self.assertIn("model.layers.1.self_attn.out_proj", v)
        self.assertIn("model.layers.0.conv.in_proj", v)
        self.assertIn("model.layers.1.feed_forward.w2", v)
        self.assertFalse(any(self.s.INTERDIT.search(n) for n in v))
        m = transformers.Lfm2MoeForCausalLM.from_pretrained(self.modele)
        poses, n = self.s.poser_lora(m, 4, 4, v)
        self.assertEqual(sorted(poses), v)
        self.assertFalse(any("experts" in k or ".gate" in k for k in poses))
        # 26 modules et 66 pour la vraie configuration de LFM2-8B-A1B (6 attentions, 18 convolutions, 2 denses)
        vrai = json.load(open(os.path.expanduser("~/.cache/agent-sous-charge/tokenizers/lfm2-8b-a1b-7ed1404/config.json")))
        self.assertEqual(len(self.s.cibles_attendues(transformers.Lfm2MoeConfig(**vrai))), 66)

    def test_perte_des_seules_cibles_egale_a_transformers(self):
        m = transformers.Lfm2MoeForCausalLM.from_pretrained(self.modele).eval()
        e = self.s.lire_corpus(self.corpus, self.sha)[0]
        ids = torch.tensor([e["ids"]])
        lab = [-100] * len(e["ids"])
        for a, b in e["cibles"]:
            lab[a:b] = e["ids"][a:b]
        with torch.no_grad():
            ref = m(input_ids=ids, labels=torch.tensor([lab])).loss.item()
            pos = self.s.positions(e)
            h = m.model(input_ids=ids, use_cache=False).last_hidden_state[0]
            z = m.get_output_embeddings()(h[[t - 1 for t in pos]])
            notre = torch.nn.functional.cross_entropy(z, torch.tensor([e["ids"][t] for t in pos])).item()
        self.assertAlmostEqual(ref, notre, places=4)

    def test_corpus_d_une_autre_empreinte_refuse(self):
        r = self.lancer("entrainer", "--donnees", self.corpus, "--modele", self.modele, "--sortie", os.path.join(self.t, "a"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sha256", r.stdout + r.stderr)

    def test_entrainement_puis_fusion_exacte(self):
        A = os.path.join(self.t, "a")
        r = self.lancer("entrainer", "--donnees", self.corpus, "--modele", self.modele, "--sortie", A, "--sha", self.sha,
                        "--rang", "4", "--alpha", "8", "--lr", "5e-3", "--accumulation", "2", "--epoques", "3",
                        "--part-val", "0.2", "--pas-mesure", "2", "--journal-tous", "1")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        L = [json.loads(x) for x in open(os.path.join(A, "entrainement.jsonl"))]
        v = [x["perte"] for x in L if x["evenement"] == "validation"]
        self.assertLess(v[-1], v[0])
        d = [x for x in L if x["evenement"] == "donnees"][0]
        self.assertGreater(d["validation"], 0)
        self.assertTrue([x for x in L if x["evenement"] == "projection"])
        meta = json.load(open(os.path.join(A, "adaptateur.json")))
        self.assertEqual(len(meta["cibles"]), 18)
        M = os.path.join(self.t, "fusion")
        r = self.lancer("fusionner", "--modele", self.modele, "--adaptateur", A, "--sortie", M)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        from safetensors.torch import load_file
        ad = load_file(os.path.join(A, "adaptateur.safetensors"))
        avec = transformers.Lfm2MoeForCausalLM.from_pretrained(self.modele).eval()
        poses, _ = self.s.poser_lora(avec, meta["rang"], meta["alpha"], meta["cibles"])
        with torch.no_grad():
            for n, e in poses.items():
                e.lora_A.copy_(ad[f"{n}.lora_A"]); e.lora_B.copy_(ad[f"{n}.lora_B"])
        fus = transformers.Lfm2MoeForCausalLM.from_pretrained(M).eval()
        orig = transformers.Lfm2MoeForCausalLM.from_pretrained(self.modele).eval()
        ids = torch.tensor([self.s.lire_corpus(self.corpus, self.sha)[3]["ids"]])
        with torch.no_grad():
            la, lf, lo = avec(input_ids=ids).logits, fus(input_ids=ids).logits, orig(input_ids=ids).logits
        self.assertLess((la - lf).abs().max().item(), 1e-3)
        self.assertGreater((lo - lf).abs().max().item(), 1e-3)
        self.assertEqual(json.load(open(os.path.join(M, "fusion.json")))["poids_modifies"], 18)

    def test_un_adaptateur_par_epoque(self):
        """(location 2 du 22/11) --sauver-par-epoque : epoque-1..3, chacun fusionnable, différents entre eux ; le dernier
        égal à l'adaptateur final ; une perte de validation par époque."""
        A = os.path.join(self.t, "a")
        r = self.lancer("entrainer", "--donnees", self.corpus, "--modele", self.modele, "--sortie", A, "--sha", self.sha,
                        "--rang", "4", "--alpha", "8", "--lr", "5e-3", "--accumulation", "2", "--epoques", "3",
                        "--part-val", "0.2", "--pas-mesure", "2", "--journal-tous", "1", "--sauver-par-epoque")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        from safetensors.torch import load_file
        L = [json.loads(x) for x in open(os.path.join(A, "entrainement.jsonl"))]
        ppe = [x for x in L if x["evenement"] == "donnees"][0]["pas_par_epoque"]
        self.assertEqual([x["epoque"] for x in L if x.get("adaptateur_epoque")], [1, 2, 3])
        t = {}
        for e in (1, 2, 3):
            m = json.load(open(os.path.join(A, f"epoque-{e}", "adaptateur.json")))
            self.assertEqual((m["epoque"], m["pas"], m["partiel"]), (e, e * ppe, False))
            t[e] = load_file(os.path.join(A, f"epoque-{e}", "adaptateur.safetensors"))
        k = next(iter(t[1]))
        self.assertGreater((t[1][k] - t[2][k]).abs().max().item(), 0)
        fin = load_file(os.path.join(A, "adaptateur.safetensors"))
        self.assertTrue(all(torch.equal(fin[x], t[3][x]) for x in fin))
        r = self.lancer("fusionner", "--modele", self.modele, "--adaptateur", os.path.join(A, "epoque-2"), "--sortie", os.path.join(self.t, "f2"))
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        # sans l'option : aucun dossier par époque (la location 1 inchangée)
        B = os.path.join(self.t, "b")
        r = self.lancer("entrainer", "--donnees", self.corpus, "--modele", self.modele, "--sortie", B, "--sha", self.sha,
                        "--rang", "4", "--alpha", "8", "--accumulation", "2", "--epoques", "2", "--part-val", "0.2", "--pas-mesure", "2")
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertFalse([x for x in os.listdir(B) if x.startswith("epoque-")])

    def test_regle_de_duree(self):
        p = self.s.plan_pas
        self.assertEqual(p(310, 1, 4, 20, 2, 120)["decision"], "plan")          # 310 × 20 s ≈ 103 min
        r = p(310, 1, 4, 30, 2, 120)                                             # 155 min : réduit à ce qui tient
        self.assertEqual(r["decision"], "reduit"); self.assertLessEqual(2 + (r["pas"] - 4) * 30 / 60, 120)
        self.assertGreaterEqual(r["pas"], 155)
        self.assertEqual(p(310, 1, 4, 60, 2, 120)["decision"], "arret")          # 118 pas < 155 (demi-époque)
        self.assertEqual(p(310, 2, 4, 10, 2, 120)["decision"], "plan")


if __name__ == "__main__":
    unittest.main()
