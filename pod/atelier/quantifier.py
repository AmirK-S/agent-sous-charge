"""Quantifie SUR LA MACHINE le 26B-A4B distillé fusionné en W4A16 (int4 symétrique en groupes de 32, activations BF16),
format compressed-tensors « pack-quantized », par GPTQ (llm-compressor), calibré sur la partie DÉVELOPPEMENT seulement
(charge.x30 calibration : l'enregistrement de la mise au point, jamais le test). Servi ensuite par vLLM 0.32.0 sans
--quantization (le format se lit dans config.json) : CompressedTensorsWNA16MoEMethod, noyaux Marlin MoE.

Sources (lues le 18/11, détail dans pod/page-depense-x30-26b.md § 2) :
- vLLM 0.32.0 : compressed_tensors_moe.py (WNA16 pour les MoE, format pack-quantized seulement), compressed_tensors_moe_wna16.py
  (backend Marlin choisi par l'oracle, groupes de 32 reconnus), tests/models/quantization/test_awq.py:110 (le 26B-A4B en
  compressed-tensors int4 chargé dans les tests de vLLM), docs/features/speculative_decoding/mtp.md:27 (assistant 26B-A4B
  pris en charge), models/utils.py get_draft_quant_config (la tête MTP garde sa propre précision) ;
- llm-compressor ≥ 0.12 (Gemma 4) ; 0.13.0 épinglé : transformers 5.9–5.14, compressed-tensors 0.18.0 (un point de
  contrôle écrit en 0.18 et servi par vLLM 0.32 avec compressed-tensors 0.17 est rapporté sur Hugging Face) ;
  routeurs, plongements, lm_head, vision et audio ignorés (exemple officiel gemma4 du 26B-A4B) ; tous les experts
  calibrés (moe_calibrate_all_experts) ; groupes de 32 : moe_intermediate_size = 704 n'est pas divisible par 128.

Lancé dans un venv à part ($W/venv-lc : llm-compressor et vLLM ne partagent pas la même version de compressed-tensors).

  python quantifier.py --modele FUSION --calibration calib.jsonl --sortie FUSION-w4a16 [--simuler]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time

IGNORER = ["lm_head", "re:.*embed.*", "re:.*router.*", "re:.*vision.*", "re:.*audio.*", r"re:.*layernorm_\d+$"]
GROUPE = 32


def ecrire(f: str, d: dict) -> None:
    json.dump(d, open(f + ".tmp", "w"), ensure_ascii=False, indent=1)
    os.replace(f + ".tmp", f)


def copier_annexes(src: str, dst: str) -> list[str]:
    """Le gabarit, le tokenizer, le processeur, la configuration de génération : tout sauf les poids et config.json."""
    pris = []
    for f in sorted(os.listdir(src)):
        p = os.path.join(src, f)
        if (os.path.isfile(p) and not f.endswith(".safetensors") and f not in ("config.json", "model.safetensors.index.json",
                                                                               "fusion.json") and not os.path.exists(os.path.join(dst, f))):
            shutil.copy2(p, os.path.join(dst, f))
            pris.append(f)
    return pris


def controler(sortie: str) -> dict:
    """Le point de contrôle écrit est-il celui que vLLM 0.32 sert en Marlin MoE ? int4, groupes de 32, pack-quantized,
    routeurs et lm_head ignorés."""
    c = json.load(open(os.path.join(sortie, "config.json")))
    q = c.get("quantization_config") or (c.get("text_config") or {}).get("quantization_config") or {}
    raisons = []
    if q.get("quant_method") != "compressed-tensors":
        raisons.append(f"quant_method {q.get('quant_method')}")
    if q.get("format") != "pack-quantized":
        raisons.append(f"format {q.get('format')} (vLLM 0.32 n'accepte que pack-quantized pour les MoE)")
    groupes = list((q.get("config_groups") or {}).values())
    w = (groupes[0] if groupes else {}).get("weights") or {}
    if w.get("num_bits") != 4 or w.get("group_size") != GROUPE or w.get("type") != "int":
        raisons.append(f"poids {w}")
    ign = " ".join(map(str, q.get("ignore") or []))
    if "lm_head" not in ign or "router" not in ign:
        raisons.append("lm_head ou routeurs non ignorés")
    octets = sum(os.path.getsize(os.path.join(sortie, f)) for f in os.listdir(sortie) if f.endswith(".safetensors"))
    return {"ok": not raisons, "raisons": raisons, "octets_poids": octets, "gio_poids": round(octets / 2**30, 2),
            "format": q.get("format"), "poids": w}


def simuler(modele: str, sortie: str) -> None:
    os.makedirs(sortie, exist_ok=True)
    c = json.load(open(os.path.join(modele, "config.json"))) if os.path.exists(os.path.join(modele, "config.json")) else {}
    c["quantization_config"] = {"quant_method": "compressed-tensors", "format": "pack-quantized", "ignore": IGNORER,
                                "config_groups": {"group_0": {"targets": ["Linear"], "weights": {
                                    "num_bits": 4, "type": "int", "symmetric": True, "strategy": "group", "group_size": GROUPE}}},
                                "simule": True}
    json.dump(c, open(os.path.join(sortie, "config.json"), "w"))
    with open(os.path.join(sortie, "model.safetensors"), "wb") as f:
        f.write(os.urandom(4096))
    time.sleep(2)


def quantifier(modele: str, calib: str, sortie: str, n: int, longueur: int) -> None:
    import torch  # noqa: F401
    from datasets import Dataset
    from llmcompressor import oneshot
    from llmcompressor.modifiers.quantization import GPTQModifier
    from transformers import AutoModelForImageTextToText, AutoTokenizer

    lignes = [json.loads(l) for l in open(calib)][:n]
    ds = Dataset.from_list([{"input_ids": x["input_ids"], "attention_mask": [1] * len(x["input_ids"])} for x in lignes])
    tok = AutoTokenizer.from_pretrained(modele)
    t0 = time.time()
    # sur le CPU (≥ 500 Gio de mémoire) : le pipeline séquentiel de GPTQ monte une couche à la fois sur la carte
    model = None
    try:   # le chargement recommandé par l'exemple gemma4 de llm-compressor, s'il existe sous ce nom dans cette version
        from llmcompressor.utils import load_context  # type: ignore
        with load_context(AutoModelForImageTextToText):
            model = AutoModelForImageTextToText.from_pretrained(modele, dtype="auto")
    except (ImportError, TypeError, AttributeError) as e:
        print(f"load_context indisponible ({e!r}) : chargement simple", flush=True)
    if model is None:
        model = AutoModelForImageTextToText.from_pretrained(modele, dtype="auto")
    print(f"chargé en {time.time() - t0:.0f} s : {type(model).__name__}", flush=True)
    if os.environ.get("QUANT_METHODE", "gptq") == "rtn":
        # (séance sglang-w4 du 20/11) GPTQ coûte ≈ 0,7 s par matrice d'expert (128 × 3 × 30 : plus de 2 h) : pour cribler la
        # VITESSE, l'arrondi direct (même schéma W4A16, groupes de 32, même format compressé, même noyau Marlin) suffit ;
        # la qualité d'un 4 bits GPTQ se mesure à part. Le contrôle exact du texte reste bloquant au service.
        from llmcompressor.modifiers.quantization import QuantizationModifier
        recette = QuantizationModifier(
            config_groups={"groupe_0": {"targets": ["Linear"], "weights": {
                "num_bits": 4, "type": "int", "symmetric": True, "strategy": "group", "group_size": GROUPE}}},
            ignore=IGNORER)
        oneshot(model=model, recipe=recette)
        print(f"arrondi direct (RTN) fini en {time.time() - t0:.0f} s", flush=True)
        model.save_pretrained(sortie, save_compressed=True)
        tok.save_pretrained(sortie)
        return
    recette = GPTQModifier(
        config_groups={"groupe_0": {"targets": ["Linear"], "weights": {
            "num_bits": 4, "type": "int", "symmetric": True, "strategy": "group", "group_size": GROUPE}}},
        ignore=IGNORER, dampening_frac=0.01)
    # (séance sglang-w4 du 20/11) avec un jeu de calibration, oneshot exige un processeur et ne sait pas l'initialiser seul
    # pour Gemma4ForConditionalGeneration : le tokenizer, puisque la calibration est déjà tokenisée (texte seul)
    oneshot(model=model, dataset=ds, recipe=recette, max_seq_length=longueur, num_calibration_samples=len(lignes),
            moe_calibrate_all_experts=True, processor=tok)
    print(f"GPTQ fini en {time.time() - t0:.0f} s", flush=True)
    model.save_pretrained(sortie, save_compressed=True)
    tok.save_pretrained(sortie)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modele", required=True)
    p.add_argument("--calibration", required=True)
    p.add_argument("--sortie", required=True)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("--longueur", type=int, default=2048)
    p.add_argument("--simuler", action="store_true")
    a = p.parse_args()
    etat = os.path.join(os.path.dirname(a.sortie.rstrip("/")), "quantification.json")
    tmp = a.sortie.rstrip("/") + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    t0 = time.time()
    ecrire(etat, {"etat": "en cours", "debut": int(t0), "modele": a.modele, "sortie": a.sortie, "groupe": GROUPE, "ignore": IGNORER})
    try:
        if a.simuler:
            simuler(a.modele, tmp)
        else:
            quantifier(a.modele, a.calibration, tmp, a.n, a.longueur)
        annexes = copier_annexes(a.modele, tmp)
        c = controler(tmp)
    except Exception as e:  # noqa: BLE001
        ecrire(etat, {"etat": "echec", "erreur": repr(e)[:2000], "duree_s": int(time.time() - t0)})
        print(f"ÉCHEC : {e!r}", file=sys.stderr)
        return 1
    if not c["ok"]:
        ecrire(etat, {"etat": "echec", "erreur": "point de contrôle non conforme : " + "; ".join(c["raisons"]), "controle": c})
        return 1
    shutil.rmtree(a.sortie, ignore_errors=True)
    os.replace(tmp, a.sortie)
    ecrire(etat, {"etat": "fait", "duree_s": int(time.time() - t0), "controle": c, "annexes": annexes, "simule": a.simuler,
                  "groupe": GROUPE, "ignore": IGNORER, "calibration": a.calibration})
    print(json.dumps(c), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
