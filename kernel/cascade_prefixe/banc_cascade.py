"""Banc de la cascade, sur la H100 (R1, à côté du profileur) : justesse et chronométrage aux formes du banc.

Formes de Gemma 4 31B, couches pleines : 32 têtes de requête, 4 têtes KV, tête de 512, pages de 32 tokens.
Préfixe commun de 5 568 tokens (174 pages), partie propre d'environ 720 tokens, 4 tokens de requête par séquence
(MTP à 3 tokens proposés), lots de 1 à 64. On compare l'appel d'origine (une passe par séquence sur tout le contexte)
à la cascade (préfixe une fois, partie propre, fusion), même noyau (FA4), même cache.

  python kernel/cascade_prefixe/banc_cascade.py --sortie cascade.json
Critères (écrits d'avance) : écart maximal sous 2e-2 en BF16 contre l'appel d'origine (le bruit d'un ordre de
réduction différent), et le temps de chaque lot. La cascade entre dans la recherche conjointe si elle gagne à 16
séquences et plus.
"""
import argparse
import json
import sys
import time

import torch

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import cascade_torch as ct  # noqa: E402

H, HKV, D, BS = 32, 4, 512, 32
PREFIXE, PROPRE, Q = 5_568, 720, 4


def chrono(f, n=20):
    for _ in range(3):
        f()
    torch.cuda.synchronize(); t = time.perf_counter()
    for _ in range(n):
        f()
    torch.cuda.synchronize()
    return (time.perf_counter() - t) / n


def un_lot(R, noyau, fusion, fa_version, dev="cuda", dtype=torch.bfloat16):
    pb, sb = PREFIXE // BS, -(-(PROPRE + Q) // BS)
    n_blocs = pb + R * sb
    kc = torch.randn(n_blocs, BS, HKV, D, device=dev, dtype=dtype)
    vc = torch.randn(n_blocs, BS, HKV, D, device=dev, dtype=dtype)
    table = torch.zeros(R, pb + sb, dtype=torch.int32, device=dev)
    table[:, :pb] = torch.arange(pb, device=dev, dtype=torch.int32)
    for r in range(R):
        table[r, pb:] = torch.arange(pb + r * sb, pb + (r + 1) * sb, device=dev, dtype=torch.int32)
    seq = torch.full((R,), PREFIXE + PROPRE + Q, dtype=torch.int32, device=dev)
    cu = torch.arange(0, (R + 1) * Q, Q, dtype=torch.int32, device=dev)
    q = torch.randn(R * Q, H, D, device=dev, dtype=dtype)
    scale = D ** -0.5
    ref, cas = torch.empty_like(q), torch.empty_like(q)

    def origine():
        noyau(q=q, k=kc, v=vc, out=ref, cu_seqlens_q=cu, max_seqlen_q=Q, seqused_k=seq,
              max_seqlen_k=PREFIXE + PROPRE + Q, softmax_scale=scale, causal=True, block_table=table,
              fa_version=fa_version)

    def cascade():
        ct.attention_cascade(query=q, key_cache=kc, value_cache=vc, output=cas, cu_seqlens_q=cu, max_seqlen_q=Q,
                             seq_lens=seq, max_seq_len=PREFIXE + PROPRE + Q, block_table=table, n_blocs=pb,
                             taille_bloc=BS, scale=scale, fa_version=fa_version, noyau=noyau, fusion=fusion)

    origine(); cascade(); torch.cuda.synchronize()
    ecart = (ref.float() - cas.float()).abs().max().item()
    return {"lot": R, "origine_ms": 1e3 * chrono(origine), "cascade_ms": 1e3 * chrono(cascade), "ecart_max": ecart,
            "plan_blocs": ct.blocs_communs(table, seq, cu[1:] - cu[:-1], BS, R)}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--sortie", required=True); ap.add_argument("--fa", type=int, default=4)
    a = ap.parse_args(argv)
    from vllm.vllm_flash_attn import flash_attn_varlen_func
    from vllm._custom_ops import merge_attn_states
    res = [un_lot(R, flash_attn_varlen_func, merge_attn_states, a.fa) for R in (1, 2, 4, 8, 16, 24, 32, 48, 64)]
    json.dump(res, open(a.sortie, "w"), indent=1)
    for x in res:
        print(x)
    ok = all(x["ecart_max"] < 2e-2 and x["plan_blocs"] == PREFIXE // BS for x in res if x["lot"] >= 48)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
