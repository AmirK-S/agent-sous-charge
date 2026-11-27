"""Micro-banc de copie hôte vers carte aux formes du cache de Gemma 4 31B (E3 v31, plan § 13), pour la H100.

Ce qu'il mesure, en Go/s et en millisecondes par chargement d'une conversation :
  - **le chargement d'une conversation** : la fenêtre glissante (32 pages de 32 tokens sur 50 couches) et la partie
    propre des couches pleines (23 pages sur 10 couches), soit environ 0,9 Go en environ 1 830 descripteurs ;
  - par trois chemins :
    (a) `cuMemcpyBatchAsync` en un appel, celui du connecteur simple (`vllm.v1.simple_kv_offload.cuda_mem_ops`) ;
    (b) `swap_blocks_batch`, celui du connecteur natif (`vllm._custom_ops`), s'il existe ;
    (c) une copie torch par page (la référence naïve) ;
  - sur un flux de basse priorité (le simple aujourd'hui) puis de priorité normale ;
  - à vide, puis pendant un calcul qui occupe la carte (des multiplications de matrices en boucle, comme le décodage) ;
  - pour 1 puis 8 chargements à la fois.

La mémoire de l'hôte est allouée sans `pin_memory` puis épinglée par `cudaHostRegister`, comme le simple (et comme le
correctif `AGENT_OFFLOAD_PRIVE`).

    python kernel/offload_hote/banc_copie.py --sortie copie.json        # sur la H100
    python kernel/offload_hote/banc_copie.py a-sec                      # sur le Mac : le plan des descripteurs seulement

Critère écrit d'avance : si (a) dépasse 40 Go/s par chargement à vide et 25 pendant le calcul, la copie n'est pas le
goulot. Les « environ 10 Go/s vus par une requête » viennent alors du temps entre la copie et la reprise de la requête
(le connecteur ne voit la fin d'une copie qu'en interrogeant un événement à chaque pas de l'ordonnanceur).
"""
from __future__ import annotations

import argparse
import json
import sys
import time

COUCHES_GLISSANTES, COUCHES_PLEINES = 50, 10
PAGE_TOKENS = 32
OCTETS_PAGE_GLISSANTE = PAGE_TOKENS * 16 * 256 * 2 * 2      # 524 288 o (K et V, BF16)
OCTETS_PAGE_PLEINE = PAGE_TOKENS * 4 * 512 * 2 * 2          # 262 144 o
PAGES_FENETRE = 1024 // PAGE_TOKENS                          # 32
PAGES_PROPRES_PLEINES = 23                                   # environ 720 tokens propres


def plan_chargement(pages_fenetre=PAGES_FENETRE, pages_pleines=PAGES_PROPRES_PLEINES):
    """Les (couche, page, octets) d'un chargement : pur Python, testé sur le Mac."""
    d = [("g", c, p, OCTETS_PAGE_GLISSANTE) for c in range(COUCHES_GLISSANTES) for p in range(pages_fenetre)]
    d += [("p", c, p, OCTETS_PAGE_PLEINE) for c in range(COUCHES_PLEINES) for p in range(pages_pleines)]
    return d


def resume_plan(d):
    return {"descripteurs": len(d), "octets": sum(x[3] for x in d), "go": round(sum(x[3] for x in d) / 1e9, 3)}


def banc(sortie, n_conv_hote=64):
    import torch
    dev = torch.device("cuda")
    ops = None
    try:
        from vllm.v1.simple_kv_offload import cuda_mem_ops as ops
    except Exception as e:  # noqa: BLE001
        print("cuda_mem_ops indisponible :", e)
    swap = None
    try:
        from vllm import _custom_ops as co
        swap = getattr(co, "swap_blocks_batch", None)
    except Exception:  # noqa: BLE001
        pass
    plan = plan_chargement()
    pages_par_conv_g, pages_par_conv_p = PAGES_FENETRE, PAGES_PROPRES_PLEINES
    # une couche = un tenseur [pages, octets_page] sur la carte et sur l'hôte (64 conversations côté hôte)
    gpu, cpu = {}, {}
    for c in range(COUCHES_GLISSANTES):
        n = n_conv_hote * pages_par_conv_g
        gpu[f"g{c}"] = torch.empty((n, OCTETS_PAGE_GLISSANTE), dtype=torch.int8, device=dev)
        cpu[f"g{c}"] = torch.zeros((n, OCTETS_PAGE_GLISSANTE), dtype=torch.int8)
    for c in range(COUCHES_PLEINES):
        n = n_conv_hote * pages_par_conv_p
        gpu[f"p{c}"] = torch.empty((n, OCTETS_PAGE_PLEINE), dtype=torch.int8, device=dev)
        cpu[f"p{c}"] = torch.zeros((n, OCTETS_PAGE_PLEINE), dtype=torch.int8)
    for t in cpu.values():
        err = torch.cuda.cudart().cudaHostRegister(t.data_ptr(), t.nbytes, 0)
        assert int(err) == 0, f"cudaHostRegister : {err}"
    octets_conv = resume_plan(plan)["octets"]
    a = torch.randn(8192, 8192, device=dev, dtype=torch.bfloat16)
    calcul = {"actif": False}

    def occuper(n=6):
        for _ in range(n):
            a @ a

    res = []
    lo, hi = torch.cuda.Stream.priority_range()
    for prio_nom, prio in (("basse", lo), ("normale", 0)):
        s = torch.cuda.Stream(priority=prio)
        params = ops.build_params(cpu, gpu, s) if ops else None
        for k in (1, 8):
            ids_g = [list(range(i * pages_par_conv_g, (i + 1) * pages_par_conv_g)) for i in range(k)]
            ids_p = [list(range(i * pages_par_conv_p, (i + 1) * pages_par_conv_p)) for i in range(k)]
            for sous_calcul in (False, True):
                for chemin in ("batch", "torch"):
                    if chemin == "batch" and params is None:
                        continue
                    torch.cuda.synchronize()
                    if sous_calcul:
                        occuper(20)          # la carte est occupée pendant les copies
                    t0 = time.perf_counter()
                    with torch.cuda.stream(s):
                        if chemin == "batch":
                            # le simple ne prend qu'une liste de pages pour toutes les couches : on passe deux fois
                            # (glissantes puis pleines) en restreignant les paramètres aux couches de chaque groupe
                            for groupe, ids in (("g", ids_g), ("p", ids_p)):
                                cles = [c for c in cpu if c.startswith(groupe)]
                                pg = ops.build_params({c: cpu[c] for c in cles}, {c: gpu[c] for c in cles}, s)
                                flat = [x for l in ids for x in l]
                                ops.copy_blocks(flat, flat, pg)
                        else:
                            for i in range(k):
                                for c, t in gpu.items():
                                    ids = ids_g[i] if c.startswith("g") else ids_p[i]
                                    t[ids[0]:ids[-1] + 1].copy_(cpu[c][ids[0]:ids[-1] + 1], non_blocking=True)
                    s.synchronize()
                    dt = time.perf_counter() - t0
                    torch.cuda.synchronize()
                    res.append({"priorite": prio_nom, "chargements": k, "sous_calcul": sous_calcul, "chemin": chemin,
                                "ms": round(1e3 * dt, 2), "go_s": round(k * octets_conv / dt / 1e9, 1)})
                    print(res[-1], flush=True)
    out = {"plan": resume_plan(plan), "swap_blocks_batch_disponible": swap is not None, "mesures": res}
    json.dump(out, open(sortie, "w"), indent=1)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", nargs="?", default="carte", choices=("carte", "a-sec"))
    ap.add_argument("--sortie", default="copie.json")
    a = ap.parse_args(argv)
    if a.mode == "a-sec":
        print(json.dumps(resume_plan(plan_chargement())))
        return 0
    return banc(a.sortie)


if __name__ == "__main__":
    sys.exit(main())
