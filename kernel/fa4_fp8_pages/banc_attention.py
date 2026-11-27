"""Banc de l'attention de Gemma 4 31B aux formes du banc (E3 v18, banc/kernel-plan.md section 2.16), sur H100.

Deux usages, chacun dans son propre processus (les noyaux corrigés ne se chargent que sous le greffon) :
  K1   python banc_attention.py temps --moteurs fa4_bf16,triton_fp8,fa4_fp8,fa3_fp8 --sortie k1.json
  K2a  python banc_attention.py sorties --moteur fa4_fp8 --page-pleine 64 --sortie ref64.pt     (noyau d'origine)
  K2b  AGENT_FA4_FP8_PAGE=32 AGENT_FA4_CUTE_DIR=... PYTHONPATH=greffon:$PYTHONPATH \\
       python banc_attention.py sorties --moteur fa4_fp8 --page-pleine 32 --sortie cand32.pt  (noyau corrigé)
       python banc_attention.py comparer ref64.pt cand32.pt --sortie k2.json                  (partout, sur CPU)
  à sec : python banc_attention.py a-sec   (sans torch : formes, plan des cas, cohérence des pages)

Les formes (mesurées le 09 et 10/11, configuration finale) :
  - couches pleines : 32 têtes de requête, 4 têtes KV, dimension 512, contexte entier ;
  - couches glissantes : 32 têtes de requête, 16 têtes KV, dimension 256, fenêtre de 1 024 ;
  - « decodage » : un pas du MTP, 4 tokens de requête par séquence, lot de 40, contexte de 6 300 tokens ;
  - « preremplissage » : 8 morceaux de 256 tokens à la fin d'un contexte de 6 300.

Le temps d'une forme est la somme des couches du modèle : 50 × glissante + 10 × pleine, en médiane de 50 appels après
10 de chauffe (événements CUDA). Les découpes sont bornées à 1 (num_splits=1), comme au rejeu forcé.
Les sorties (K2) sont celles de la couche pleine, la seule que le noyau corrigé touche ; le contenu logique du cache
(K et V en FP8, même graine) est le même pour toutes les tailles de page : seule la pagination change.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

ICI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import decisions  # noqa: E402

COUCHES = {"glissante": dict(hq=32, hkv=16, d=256, fenetre=1024, nombre=50),
           "pleine": dict(hq=32, hkv=4, d=512, fenetre=None, nombre=10)}
FORMES = {"decodage": dict(lot=40, q=4, ctx=6300), "preremplissage": dict(lot=8, q=256, ctx=6300)}
# Taille de page par moteur et par couche, comme dans le service correspondant (journaux du 09 et du 10/11)
PAGES = {"fa4_bf16": {"glissante": 16, "pleine": 32},      # moteur "video":0, plus petit commun multiple 32
         "triton_fp8": {"glissante": 16, "pleine": 32},    # --attention-backend TRITON_ATTN --block-size 16
         "fa4_fp8": {"glissante": 64, "pleine": 64},       # FP8 de vLLM : blocs de 64 (FA4 pour les pleines)
         "fa3_fp8": {"glissante": 64, "pleine": None}}     # FP8 de vLLM : FA3 pour les glissantes
GRAINE = 2026


def plan(moteurs):
    """Les cas joués : (moteur, couche, forme, page). Sans torch."""
    cas = []
    for m in moteurs:
        for c in COUCHES:
            p = PAGES[m][c]
            if p is None:
                continue
            for f in FORMES:
                cas.append((m, c, f, p))
    return cas


def pages_coherentes(ctx, q, page, largeur):
    """La table de pages couvre le contexte, et sa largeur est un multiple des pages par tuile de 64 (K2, interface)."""
    besoin = math.ceil((ctx + q) / page)
    return besoin <= largeur and (64 % page == 0) and (largeur % (64 // page) == 0 if page < 64 else True)


# --------------------------------------------------------------------------------- GPU seulement
def _torch():
    import torch  # noqa: PLC0415
    return torch


def cas_tenseurs(couche, forme, page, fp8, graine=GRAINE):
    """q (bf16), caches K et V paginés (fp8 e4m3 à l'échelle 1,0, ou bf16), table de pages, longueurs."""
    torch = _torch()
    c, f = COUCHES[couche], FORMES[forme]
    g = torch.Generator(device="cuda").manual_seed(graine)
    lot, q, ctx, d, hkv, hq = f["lot"], f["q"], f["ctx"], c["d"], c["hkv"], c["hq"]
    longueur = ctx + q
    # Le contenu logique ne dépend pas de la page : tiré une fois par (couche, forme, graine).
    k_log = torch.randn(lot, longueur, hkv, d, generator=g, device="cuda", dtype=torch.float32)
    v_log = torch.randn(lot, longueur, hkv, d, generator=g, device="cuda", dtype=torch.float32)
    qq = torch.randn(lot * q, hq, d, generator=g, device="cuda", dtype=torch.float32).to(torch.bfloat16)
    largeur = math.ceil(32768 / page)      # comme vLLM : cdiv(max_model_len, block_size)
    par_seq = math.ceil(longueur / page)
    n_pages = lot * par_seq + 1            # la page 0 est la page nulle de vLLM
    perm = torch.randperm(n_pages - 1, generator=torch.Generator().manual_seed(graine + page)) + 1
    table = torch.zeros(lot, largeur, dtype=torch.int32, device="cuda")
    table[:, :par_seq] = perm.view(lot, par_seq).to(torch.int32).cuda()
    dt = torch.float8_e4m3fn if fp8 else torch.bfloat16
    k_cache = torch.zeros(n_pages, page, hkv, d, device="cuda", dtype=dt)
    v_cache = torch.zeros_like(k_cache)
    for b in range(lot):
        for p in range(par_seq):
            s = slice(p * page, min((p + 1) * page, longueur))
            n = s.stop - s.start
            k_cache[table[b, p], :n] = k_log[b, s].clamp(-448, 448).to(dt)
            v_cache[table[b, p], :n] = v_log[b, s].clamp(-448, 448).to(dt)
    cu_q = torch.arange(0, lot * q + 1, q, dtype=torch.int32, device="cuda")
    seqused = torch.full((lot,), longueur, dtype=torch.int32, device="cuda")
    descale = torch.ones(lot, hkv, dtype=torch.float32, device="cuda") if fp8 else None
    return dict(q=qq, k=k_cache, v=v_cache, table=table, cu_q=cu_q, seqused=seqused, max_q=q, max_k=longueur,
                descale=descale, fenetre=c["fenetre"], scale=1.0 / math.sqrt(d))


def appel(moteur, t):
    torch = _torch()
    fen = [t["fenetre"] - 1, 0] if t["fenetre"] else [-1, -1]
    if moteur.startswith(("fa4", "fa3")):
        from vllm.vllm_flash_attn import flash_attn_varlen_func  # noqa: PLC0415
        q, q_descale = t["q"], None
        if moteur == "fa3_fp8":     # FA3 en FP8 veut aussi une requête FP8 (vLLM la quantifie : protocole, § 10)
            q, q_descale = t["q"].to(torch.float8_e4m3fn), t["descale"]
        return flash_attn_varlen_func(
            q, t["k"], t["v"], t["max_q"], t["cu_q"], t["max_k"], seqused_k=t["seqused"],
            softmax_scale=t["scale"], causal=True, window_size=fen, block_table=t["table"],
            q_descale=q_descale, k_descale=t["descale"], v_descale=t["descale"], num_splits=1,
            fa_version=4 if moteur.startswith("fa4") else 3)
    if moteur == "triton_fp8":
        from vllm.v1.attention.ops.triton_unified_attention import unified_attention  # noqa: PLC0415
        out = torch.empty_like(t["q"])
        ks = t["descale"][:1, :1].reshape(1) if t["descale"] is not None else None
        unified_attention(t["q"], t["k"], t["v"], out, t["cu_q"], t["max_q"], t["seqused"], t["max_k"], t["scale"],
                          True, tuple(fen), t["table"], 0, None, ks, ks)
        return out
    raise ValueError(moteur)


def chrono(fn, n=50, chauffe=10):
    torch = _torch()
    for _ in range(chauffe):
        fn()
    torch.cuda.synchronize()
    d = []
    for _ in range(n):
        a, b = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        a.record(); fn(); b.record(); torch.cuda.synchronize()
        d.append(a.elapsed_time(b) / 1000)
    d.sort()
    return d[len(d) // 2]


def mesurer_temps(moteurs):
    """K1 : temps par forme et par moteur, sommés sur les couches du modèle."""
    res, detail = {}, []
    for m in moteurs:
        for f in FORMES:
            total = 0.0
            for c, spec in COUCHES.items():
                p = PAGES[m][c]
                if p is None:                       # fa3_fp8 n'a pas de couche pleine : FA4 FP8 la sert
                    p, mm = PAGES["fa4_fp8"][c], "fa4_fp8"
                else:
                    mm = m
                try:
                    t = cas_tenseurs(c, f, p, fp8=m.endswith("fp8"))
                    s = chrono(lambda: appel(mm, t))
                except Exception as e:  # noqa: BLE001  (un moteur qui refuse une forme est noté, pas fatal)
                    detail.append(dict(moteur=m, couche=c, forme=f, page=p, erreur=repr(e)[:300]))
                    total = float("inf")
                    continue
                detail.append(dict(moteur=m, couche=c, forme=f, page=p, secondes=s))
                total += spec["nombre"] * s
            res[(m, f)] = total
    return res, detail


def sorties(moteur, page_pleine):
    """K2 : sorties de la couche pleine (les deux formes), plus quatre requêtes jouées seules (invariance au lot)."""
    torch = _torch()
    out = {}
    for f in FORMES:
        t = cas_tenseurs("pleine", f, page_pleine, fp8=True)
        o = appel(moteur, t).float().cpu()
        out[f] = o
        seules = []
        for b in range(4):
            q = FORMES[f]["q"]
            t1 = dict(t, q=t["q"][b * q:(b + 1) * q], table=t["table"][b:b + 1], seqused=t["seqused"][b:b + 1],
                      cu_q=t["cu_q"][:2], descale=t["descale"][b:b + 1])
            seules.append(appel(moteur, t1).float().cpu())
        out[f + "_seules"] = torch.cat(seules)
        out[f + "_temps"] = chrono(lambda: appel(moteur, t))
    return out


def comparer(ref, cand):
    """Écarts en ulp FP16 entre deux jeux de sorties (CPU)."""
    torch = _torch()
    rapport = {}
    for f in FORMES:
        a, b = ref[f].half(), cand[f].half()
        ia = a.view(torch.int16).int(); ib = b.view(torch.int16).int()
        oa = torch.where(ia < 0, -32768 - ia, ia); ob = torch.where(ib < 0, -32768 - ib, ib)
        d = (oa - ob).abs()
        q = FORMES[f]["q"]
        lot_seules = cand[f + "_seules"].half()
        invariant = torch.equal(lot_seules, cand[f][: 4 * q].half())
        rapport[f] = dict(ulp_max=int(d.max()), part_1ulp=float((d == 1).float().mean()),
                          invariant_lot=bool(invariant), temps_ref=ref[f + "_temps"], temps_cand=cand[f + "_temps"])
    pire = max(rapport.values(), key=lambda r: r["ulp_max"])
    decision = decisions.k2(pire["ulp_max"], max(r["part_1ulp"] for r in rapport.values()),
                            all(r["invariant_lot"] for r in rapport.values()),
                            sum(r["temps_cand"] for r in rapport.values()), sum(r["temps_ref"] for r in rapport.values()))
    return dict(formes=rapport, decision=decision)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("temps"); t.add_argument("--moteurs", default="fa4_bf16,triton_fp8,fa4_fp8,fa3_fp8")
    t.add_argument("--sortie", required=True)
    s = sp.add_parser("sorties"); s.add_argument("--moteur", default="fa4_fp8")
    s.add_argument("--page-pleine", type=int, required=True); s.add_argument("--sortie", required=True)
    c = sp.add_parser("comparer"); c.add_argument("ref"); c.add_argument("cand"); c.add_argument("--sortie", required=True)
    sp.add_parser("a-sec")
    a = ap.parse_args(argv)
    if a.cmd == "a-sec":
        cas = plan(PAGES)
        ok = all(pages_coherentes(FORMES[f]["ctx"], FORMES[f]["q"], p, math.ceil(32768 / p)) for _, _, f, p in cas)
        print(json.dumps(dict(cas=len(cas), pages_coherentes=ok), ensure_ascii=False))
        return 0 if ok else 1
    torch = _torch()
    if a.cmd == "temps":
        moteurs = a.moteurs.split(",")
        res, detail = mesurer_temps(moteurs)
        out = dict(detail=detail, total={f"{m}|{f}": v for (m, f), v in res.items()})
        if {"fa4_bf16", "triton_fp8"} <= set(moteurs):
            out["decision_k1"] = decisions.k1(res)
        pathlib.Path(a.sortie).write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(json.dumps(out.get("decision_k1", out["total"]), ensure_ascii=False))
    elif a.cmd == "sorties":
        torch.save(sorties(a.moteur, a.page_pleine), a.sortie)
        print(f"sorties -> {a.sortie}")
    else:
        r = comparer(torch.load(a.ref), torch.load(a.cand))
        pathlib.Path(a.sortie).write_text(json.dumps(r, ensure_ascii=False, indent=1))
        print(json.dumps(r["decision"], ensure_ascii=False))
        return 0 if r["decision"]["suite"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
