"""Un pas de préremplissage et des pas de décodage de la configuration finale, hors ligne, pour Nsight Compute
(charge/NSIGHT.md : jamais sur le serveur en charge). Lancé par pod/r1-h100.sh sous
`ncu --nvtx --nvtx-include "<phase>/"` : seules les plages NVTX « preremplissage » ou « decodage » sont profilées.

- Le modèle : celui du service (révision, FP8 en ligne, gabarit sans importance : prompts en tokens), en mode eager
  (`enforce_eager=True` : chaque kernel lancé seul, que ncu sait profiler ; les graphes CUDA le cacheraient) ;
- préremplissage : un prompt enregistré (6 300 tokens environ), 1 token de sortie, sans cache de préfixe ;
- décodage : 32 prompts enregistrés préremplis hors plage (cache de préfixe allumé), puis rejoués dans la plage : le
  préremplissage y est servi par le cache, il reste les 20 pas de décodage du lot.

  python pod/ncu_pas.py --enregistrement seance/rejeu/conversations.jsonl --speculative-config '{…}' --phase decodage
"""
import argparse
import json


def prompts(chemin, n):
    sortie = []
    for brut in open(chemin):
        l = json.loads(brut)
        if l.get("type") == "appel" and l.get("rang") == 0:
            sortie.append(l["prompt_token_ids"])
            if len(sortie) >= n:
                break
    return sortie


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--enregistrement", required=True)
    a.add_argument("--speculative-config", default="")
    a.add_argument("--phase", choices=["preremplissage", "decodage"], required=True)
    a.add_argument("--lot", type=int, default=32)
    x = a.parse_args()
    import os
    # le moteur de vLLM V1 dans ce processus (sinon il tourne dans un processus à part, hors des plages NVTX d'ici)
    os.environ.setdefault("VLLM_ENABLE_V1_MULTIPROCESSING", "0")
    import torch
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    kw = dict(model="google/gemma-4-31B-it", revision="842da3794eaa0b77d5f08bae87a17459d91ff475", quantization="fp8",
              max_model_len=16384, gpu_memory_utilization=0.90, enforce_eager=True, enable_prefix_caching=x.phase == "decodage",
              max_num_seqs=max(x.lot, 8), limit_mm_per_prompt={"image": 0, "audio": 0, "video": 0})
    if x.speculative_config:
        kw["speculative_config"] = json.loads(x.speculative_config)
    llm = LLM(**kw)
    p = prompts(x.enregistrement, x.lot)
    if x.phase == "preremplissage":
        llm.generate([TokensPrompt(prompt_token_ids=p[1])], SamplingParams(max_tokens=1, temperature=0), use_tqdm=False)  # chauffe
        torch.cuda.synchronize()
        torch.cuda.nvtx.range_push("preremplissage")
        llm.generate([TokensPrompt(prompt_token_ids=p[0])], SamplingParams(max_tokens=1, temperature=0), use_tqdm=False)
        torch.cuda.synchronize()
        torch.cuda.nvtx.range_pop()
    else:
        params = SamplingParams(max_tokens=20, min_tokens=20, ignore_eos=True, temperature=0)
        llm.generate([TokensPrompt(prompt_token_ids=q) for q in p], SamplingParams(max_tokens=2, temperature=0), use_tqdm=False)
        torch.cuda.synchronize()
        # les mêmes prompts : leur préremplissage est servi par le cache, la plage couvre le décodage du lot
        torch.cuda.nvtx.range_push("decodage")
        llm.generate([TokensPrompt(prompt_token_ids=q) for q in p], params, use_tqdm=False)
        torch.cuda.synchronize()
        torch.cuda.nvtx.range_pop()
    print(json.dumps({"phase": x.phase, "prompts": len(p), "tokens_prompt_moyen": sum(map(len, p)) / len(p)}))


if __name__ == "__main__":
    main()
